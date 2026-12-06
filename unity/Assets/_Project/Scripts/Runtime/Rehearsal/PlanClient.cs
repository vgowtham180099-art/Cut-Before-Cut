using System;
using System.Collections.Generic;
using System.Text;
using System.Threading.Tasks;
using CutBeforeYouCut.Data;
using Newtonsoft.Json;
using UnityEngine.Networking;

namespace CutBeforeYouCut.Rehearsal
{
    /// <summary>Talks to the backend's resection, comparison and report endpoints (ADR 0002).</summary>
    public class PlanClient
    {
        /// <summary>
        /// Name sent as X-CBYC-User for the audit log. There are no accounts yet, so this is self-declared.
        /// </summary>
        public static string User = "xr-user";

        readonly string _server, _caseId, _base;

        public PlanClient(string serverUrl, string caseId, int twinVersion)
        {
            _server = serverUrl.TrimEnd('/');
            _caseId = UnityWebRequest.EscapeURL(caseId);
            _base = $"{_server}/cases/{_caseId}/twins/{twinVersion}";
        }

        public Task<EvaluateResponse> Evaluate(EvaluateRequest req) => SendJson<EvaluateResponse>("POST", _base + "/evaluate", req);
        public Task<PlanDoc> Save(SavePlanRequest req) => SendJson<PlanDoc>("POST", _base + "/plans", req);
        public Task<List<PlanSummary>> List() => SendJson<List<PlanSummary>>("GET", _base + "/plans", null);
        public Task<List<PlanDoc>> Revisions(string planId) =>
            SendJson<List<PlanDoc>>("GET", $"{_base}/plans/{UnityWebRequest.EscapeURL(planId)}", null);
        public Task<CompareResponse> Compare() => SendJson<CompareResponse>("GET", _base + "/compare", null);
        public Task<List<TwinVersionInfo>> TwinVersions() => SendJson<List<TwinVersionInfo>>("GET", $"{_server}/cases/{_caseId}/twins", null);

        /// <summary>Downloads the report; format is "pdf" or "json". The backend also keeps a copy and logs it.</summary>
        public Task<byte[]> Report(string format) => Send("GET", $"{_base}/report.{format}", null);

        async Task<T> SendJson<T>(string method, string url, object body) =>
            JsonConvert.DeserializeObject<T>(Encoding.UTF8.GetString(await Send(method, url, body)));

        static async Task<byte[]> Send(string method, string url, object body)
        {
            using var req = new UnityWebRequest(url, method);
            if (body != null)
            {
                req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonConvert.SerializeObject(body)));
                req.SetRequestHeader("Content-Type", "application/json");
            }
            req.SetRequestHeader("X-CBYC-User", User);
            req.downloadHandler = new DownloadHandlerBuffer();
            req.timeout = 60;
            var op = req.SendWebRequest();
            while (!op.isDone) await Task.Yield();
            if (req.result != UnityWebRequest.Result.Success)
                throw new InvalidOperationException($"{req.responseCode} {req.error}: {req.downloadHandler?.text}");
            return req.downloadHandler.data;
        }
    }
}
