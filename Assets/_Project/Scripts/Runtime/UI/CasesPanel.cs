using System;
using System.Collections.Generic;
using System.Text;
using System.Threading.Tasks;
using CutBeforeYouCut.Twin;
using Newtonsoft.Json;
using TMPro;
using UnityEngine;
using UnityEngine.Networking;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// Case picker: lists every case on the backend (latest twin version) and opens one on press.
    /// New cases appear after an upload on the desktop intake page (http://127.0.0.1:8000/) and a Refresh.
    /// </summary>
    public class CasesPanel : MonoBehaviour
    {
        [Serializable]
        public class CaseSummary
        {
            [JsonProperty("case_id")] public string CaseId;
            [JsonProperty("twin_version")] public int TwinVersion;
            [JsonProperty("dataset")] public string Dataset;
            [JsonProperty("structures")] public int Structures;
            [JsonProperty("tumours")] public int Tumours;
            [JsonProperty("review_status")] public List<string> ReviewStatus = new();
            [JsonProperty("has_masks")] public bool HasMasks;
            [JsonProperty("plans")] public int Plans;
            [JsonProperty("warnings")] public int Warnings;
        }

        public TwinLoader Loader;
        public Vector2 SizeMetres = new(0.42f, 0.60f);

        RectTransform _content;
        TextMeshProUGUI _status;
        int _fixedRows;

        public List<CaseSummary> Cases { get; private set; } = new();

        void Awake()
        {
            _content = PanelBuilder.Canvas(transform, SizeMetres);
            PanelBuilder.Text(_content, "Cases", 16, new Color(0.6f, 0.85f, 1f), FontStyles.Bold);
            PanelBuilder.Text(_content, "<size=10><color=#AAB>Import new scans on the desktop page (backend address /), then Refresh.</color></size>", 11, Color.white);
            PanelBuilder.Button(_content, "refresh_cases", "Refresh", () => _ = Refresh());
            _status = PanelBuilder.Text(_content, "", 11, new Color(1f, 0.75f, 0.4f));
            _fixedRows = _content.childCount;
            if (Loader != null) Loader.Loaded += OnLoaded;
        }

        void Start() => _ = Refresh();

        void OnDestroy()
        {
            if (Loader != null) Loader.Loaded -= OnLoaded;
        }

        void OnLoaded(TwinLoader loader) => _ = Refresh();

        public async Task Refresh()
        {
            if (Loader == null || Loader.Source != TwinLoader.SourceKind.Server)
            {
                _status.text = "The case list needs the backend (Twin Loader source = Server).";
                return;
            }
            try
            {
                using var req = UnityWebRequest.Get(Loader.ServerUrl.TrimEnd('/') + "/cases/summary");
                req.timeout = 15;
                var op = req.SendWebRequest();
                while (!op.isDone) await Task.Yield();
                if (req.result != UnityWebRequest.Result.Success) throw new InvalidOperationException(req.error);
                Cases = JsonConvert.DeserializeObject<List<CaseSummary>>(req.downloadHandler.text);
                PanelBuilder.ClearFrom(_content, _fixedRows);
                foreach (var c in Cases)
                {
                    var cs = c;
                    bool shown = Loader.Manifest != null && Loader.Manifest.CaseId == cs.CaseId && Loader.Manifest.TwinVersion == cs.TwinVersion;
                    PanelBuilder.Button(_content, "open_" + cs.CaseId, Label(cs, shown), () => Open(cs));
                }
                _status.text = Cases.Count == 0 ? "No cases yet. Import one on the desktop page." : "";
            }
            catch (Exception e)
            {
                _status.text = "Backend not reachable: " + e.Message;
            }
        }

        public static string Label(CaseSummary c, bool shown)
        {
            var sb = new StringBuilder();
            sb.Append(shown ? "> " : "").Append(c.CaseId).Append($"  v{c.TwinVersion}");
            sb.Append($"  <size=10>{c.Structures} structures, {c.Tumours} tumour{(c.Tumours == 1 ? "" : "s")}");
            if (c.ReviewStatus.Count > 0 && !(c.ReviewStatus.Count == 1 && c.ReviewStatus[0] == "reviewed"))
                sb.Append($", <color=#F96>{string.Join("/", c.ReviewStatus).Replace("ai_unreviewed", "AI unreviewed").Replace("in_review", "review pending")}</color>");
            if (!c.HasMasks) sb.Append(", <color=#F96>view only</color>");
            if (c.Plans > 0) sb.Append($", {c.Plans} plan{(c.Plans == 1 ? "" : "s")}");
            return sb.Append("</size>").ToString();
        }

        public void Open(CaseSummary c)
        {
            Loader.CaseId = c.CaseId;
            Loader.TwinVersion = c.TwinVersion;
            _status.text = $"Opening {c.CaseId} v{c.TwinVersion}...";
            _ = Loader.LoadAsync();
        }
    }
}
