using System;
using System.Collections.Generic;
using System.Text;
using System.Threading.Tasks;
using CutBeforeYouCut.Data;
using Newtonsoft.Json;
using UnityEngine.Networking;

namespace CutBeforeYouCut.Rehearsal
{
    /// <summary>Talks to the backend's resection endpoints. The backend is the source of truth (ADR 0002).</summary>
    public class PlanClient
    {
        readonly string _base;

        public PlanClient(string serverUrl, string caseId, int twinVersion)
        {
            _base = $"{serverUrl.TrimEnd('/')}/cases/{UnityWebRequest.EscapeURL(caseId)}/twins/{twinVersion}";
        }

        public Task<EvaluateResponse> Evaluate(EvaluateRequest req) => Send<EvaluateResponse>("POST", "/evaluate", req);
        public Task<PlanDoc> Save(SavePlanRequest req) => Send<PlanDoc>("POST", "/plans", req);
        public Task<List<PlanSummary>> List() => Send<List<PlanSummary>>("GET", "/plans", null);

        async Task<T> Send<T>(string method, string path, object body)
        {
            using var req = new UnityWebRequest(_base + path, method);
            if (body != null)
            {
                req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonConvert.SerializeObject(body)));
                req.SetRequestHeader("Content-Type", "application/json");
            }
            req.downloadHandler = new DownloadHandlerBuffer();
            req.timeout = 30;
            var op = req.SendWebRequest();
            while (!op.isDone) await Task.Yield();
            if (req.result != UnityWebRequest.Result.Success)
                throw new InvalidOperationException($"{req.responseCode} {req.error}: {req.downloadHandler?.text}");
            return JsonConvert.DeserializeObject<T>(req.downloadHandler.text);
        }
    }
}
