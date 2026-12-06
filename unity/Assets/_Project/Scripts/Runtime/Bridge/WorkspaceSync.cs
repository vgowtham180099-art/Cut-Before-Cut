using System;
using System.Collections.Generic;
using System.Text;
using System.Threading.Tasks;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Rehearsal;
using CutBeforeYouCut.Twin;
using CutBeforeYouCut.UI;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.Networking;

namespace CutBeforeYouCut.Bridge
{
    /// <summary>
    /// Keeps this XR app and the web portal looking at the same thing. Both clients read and write one small shared
    /// workspace document per case on the backend (case and twin version, cutting plane in LPS mm, layer visibility and
    /// opacity, selected structure). Polling is cheap (?since=revision). Remote changes are applied to the scene; local
    /// changes are detected by comparing a snapshot and pushed as partial updates. This is convenience state only:
    /// plans, volumes and the audit trail stay on the backend's own endpoints.
    /// </summary>
    public class WorkspaceSync : MonoBehaviour
    {
        public TwinLoader Loader;
        public CuttingPlaneTool Cutter;
        public TwinPanel Panel;
        public ResectionPanel Resection;
        [Tooltip("Shown in the portal as the author of a change.")]
        public string ClientName = "Unity XR";
        public float PollSeconds = 1.5f;
        public float PushSeconds = 0.35f;
        [Tooltip("Open the case the portal opens (\"Open in XR\").")]
        public bool FollowActiveCase = true;
        public bool SyncEnabled = true;

        public string Status { get; private set; } = "Not connected";
        public event Action<string> StatusChanged;

        int _wsRev, _activeRev;
        string _wsCase;
        bool _loadedOnce, _busy, _first = true;
        float _nextPoll, _nextPush;
        Snapshot _known;   // what the backend is believed to hold (updated after applying remote state or pushing)

        struct Snapshot
        {
            public bool CutOn; public Vector3 P, N; public bool HasPlane;
            public Dictionary<string, (bool vis, float op)> Layers;
            public string Selected;
        }

        void OnEnable()
        {
            if (Loader != null) { Loader.Loaded += OnLoaded; Loader.SelectionChanged += OnSelectionChanged; }
        }

        void OnDisable()
        {
            if (Loader != null) { Loader.Loaded -= OnLoaded; Loader.SelectionChanged -= OnSelectionChanged; }
        }

        void SetStatus(string s) { if (s == Status) return; Status = s; StatusChanged?.Invoke(s); }

        void Update()
        {
            if (!SyncEnabled || Loader == null || Loader.Source != TwinLoader.SourceKind.Server) return;
            if (_busy || Loader.IsLoading) return;
            if (Time.unscaledTime >= _nextPoll) { _nextPoll = Time.unscaledTime + PollSeconds; _ = PollAsync(); }
            else if (_loadedOnce && Time.unscaledTime >= _nextPush) { _nextPush = Time.unscaledTime + PushSeconds; _ = PushIfChangedAsync(); }
        }

        string Server => Loader.ServerUrl.TrimEnd('/');

        // ------------------------------------------------------------------ loading
        async void OnLoaded(TwinLoader l)
        {
            _loadedOnce = l.Manifest != null;
            _wsRev = 0; _wsCase = null; _known = default;
            if (!SyncEnabled || l.Source != TwinLoader.SourceKind.Server || l.Manifest == null) return;
            try
            {
                if (_first)
                {
                    // the portal may already have a case open: follow it instead of overwriting it with this scene's default
                    _first = false;
                    if (FollowActiveCase)
                    {
                        var a = JObject.Parse(Encoding.UTF8.GetString(await Get($"{Server}/active-case")));
                        _activeRev = a.Value<int>("revision");
                        var c = a.Value<string>("case_id"); var v = a.Value<int?>("twin_version") ?? 0;
                        if (!string.IsNullOrEmpty(c) && v > 0 && (c != l.CaseId || v != l.TwinVersion))
                        {
                            l.CaseId = c; l.TwinVersion = v;
                            SetStatus($"Opening {c} v{v} from the portal...");
                            await l.LoadAsync();
                            return;
                        }
                    }
                }
                // tell the portal which twin is open, then adopt whatever shared state already exists for it
                await Put($"{Server}/active-case", new JObject { ["case_id"] = l.Manifest.CaseId, ["twin_version"] = l.Manifest.TwinVersion, ["client"] = ClientName });
                await Put(WsUrl(l.Manifest.CaseId), new JObject { ["client"] = ClientName, ["twin_version"] = l.Manifest.TwinVersion });
                var st = JObject.Parse(Encoding.UTF8.GetString(await Get(WsUrl(l.Manifest.CaseId))));
                _wsRev = st.Value<int>("revision"); _wsCase = l.Manifest.CaseId;
                ApplyRemote(st);
                SetStatus($"Synced with portal (r{_wsRev})");
            }
            catch (Exception e) { SetStatus("Portal sync unavailable: " + e.Message); }
        }

        string WsUrl(string caseId) => $"{Server}/cases/{UnityWebRequest.EscapeURL(caseId)}/workspace";

        // ------------------------------------------------------------------ polling (remote -> here)
        async Task PollAsync()
        {
            _busy = true;
            try
            {
                if (FollowActiveCase)
                {
                    var a = JObject.Parse(Encoding.UTF8.GetString(await Get($"{Server}/active-case?since={_activeRev}")));
                    _activeRev = a.Value<int>("revision");
                    if (a.Value<bool>("changed"))
                    {
                        var c = a.Value<string>("case_id"); var v = a.Value<int?>("twin_version") ?? 0;
                        if (!string.IsNullOrEmpty(c) && v > 0 && (c != Loader.CaseId || v != Loader.TwinVersion))
                        {
                            Loader.CaseId = c; Loader.TwinVersion = v;
                            SetStatus($"Opening {c} v{v} from the portal...");
                            _busy = false;
                            await Loader.LoadAsync();
                            return;
                        }
                    }
                }
                if (_loadedOnce && Loader.Manifest != null)
                {
                    var st = JObject.Parse(Encoding.UTF8.GetString(await Get($"{WsUrl(Loader.Manifest.CaseId)}?since={(_wsCase == Loader.Manifest.CaseId ? _wsRev : 0)}")));
                    _wsRev = st.Value<int>("revision"); _wsCase = Loader.Manifest.CaseId;
                    if (st.Value<bool>("changed") && st.Value<string>("updated_by") != ClientName)
                    {
                        ApplyRemote(st);
                        SetStatus($"Portal change applied (r{_wsRev})");
                    }
                    else SetStatus($"Synced with portal (r{_wsRev})");
                }
            }
            catch (Exception e) { SetStatus("Portal sync unavailable: " + e.Message); }
            finally { _busy = false; }
        }

        void ApplyRemote(JObject st)
        {
            if (Loader.Manifest == null) return;
            var tv = st.Value<int?>("twin_version");
            if (tv.HasValue && tv.Value != Loader.Manifest.TwinVersion) return; // the state belongs to another twin version

            if (st["layers"] is JObject layers)
                foreach (var kv in layers)
                {
                    var node = Loader.Structures.Find(n => n != null && n.Id == kv.Key);
                    if (node == null || kv.Value is not JObject ls) continue;
                    if (ls.TryGetValue("visible", out var vis) && vis.Type == JTokenType.Boolean) node.Visible = vis.Value<bool>();
                    if (ls.TryGetValue("opacity", out var op) && op.Type is JTokenType.Float or JTokenType.Integer) node.Opacity = op.Value<float>();
                }
            Loader.Select(st.Value<string>("selected_structure"));

            if (st["cut"] is JObject cut && Cutter != null)
            {
                bool on = cut.Value<bool?>("enabled") ?? false;
                if (on != Cutter.Active) Cutter.SetActive(on);
                Resection?.SetCutToggle(Cutter.Active);
                if (Cutter.Active && cut["plane"] is JObject pl && pl["point_lps_mm"] is JArray pt && pl["normal_lps"] is JArray nm)
                    Cutter.SetPlaneLps(new PlanePayload
                    {
                        PointLpsMm = new[] { pt[0].Value<float>(), pt[1].Value<float>(), pt[2].Value<float>() },
                        NormalLps = new[] { nm[0].Value<float>(), nm[1].Value<float>(), nm[2].Value<float>() }
                    });
            }
            Panel?.SyncFromNodes();
            _known = Capture(); // what we now show equals what the backend holds: nothing to push back
        }

        // ------------------------------------------------------------------ pushing (here -> remote)
        void OnSelectionChanged(string id) { _nextPush = 0; }

        Snapshot Capture()
        {
            var s = new Snapshot { Layers = new Dictionary<string, (bool, float)>(), Selected = Loader.SelectedId };
            foreach (var n in Loader.Structures) if (n != null) s.Layers[n.Id] = (n.Visible, n.Opacity);
            if (Cutter != null)
            {
                s.CutOn = Cutter.Active;
                if (Cutter.Active && Cutter.Gizmo != null)
                {
                    var p = Cutter.CurrentPlaneLps();
                    s.P = new Vector3(p.PointLpsMm[0], p.PointLpsMm[1], p.PointLpsMm[2]);
                    s.N = new Vector3(p.NormalLps[0], p.NormalLps[1], p.NormalLps[2]).normalized;
                    s.HasPlane = true;
                }
            }
            return s;
        }

        async Task PushIfChangedAsync()
        {
            if (Loader.Manifest == null || _busy) return;
            var now = Capture();
            var patch = new JObject { ["client"] = ClientName };
            bool any = false;

            if (_known.Layers == null) { _known = now; return; }  // first call after load: adopt, push nothing
            var layers = new JObject();
            foreach (var kv in now.Layers)
            {
                _known.Layers.TryGetValue(kv.Key, out var old);
                var l = new JObject();
                if (!_known.Layers.ContainsKey(kv.Key) || old.vis != kv.Value.vis) l["visible"] = kv.Value.vis;
                if (!_known.Layers.ContainsKey(kv.Key) || Mathf.Abs(old.op - kv.Value.op) > 0.01f) l["opacity"] = Mathf.Round(kv.Value.op * 100f) / 100f;
                if (l.Count > 0 && _known.Layers.ContainsKey(kv.Key)) { layers[kv.Key] = l; any = true; }
            }
            if (layers.Count > 0) patch["layers"] = layers;

            if (now.Selected != _known.Selected) { patch["selected_structure"] = now.Selected ?? ""; any = true; }

            var cutPatch = new JObject();
            if (now.CutOn != _known.CutOn) { cutPatch["enabled"] = now.CutOn; any = true; }
            if (now.HasPlane && (!_known.HasPlane || (now.P - _known.P).magnitude > 0.5f || Vector3.Angle(now.N, _known.N) > 0.3f))
            {
                cutPatch["plane"] = new JObject
                {
                    ["point_lps_mm"] = new JArray(Math.Round(now.P.x, 2), Math.Round(now.P.y, 2), Math.Round(now.P.z, 2)),
                    ["normal_lps"] = new JArray(Math.Round(now.N.x, 4), Math.Round(now.N.y, 4), Math.Round(now.N.z, 4))
                };
                any = true;
            }
            if (cutPatch.Count > 0) patch["cut"] = cutPatch;
            if (!any) return;

            _busy = true;
            try
            {
                var res = JObject.Parse(Encoding.UTF8.GetString(await Put(WsUrl(Loader.Manifest.CaseId), patch)));
                _wsRev = res.Value<int>("revision"); _wsCase = Loader.Manifest.CaseId;
                _known = now;
                SetStatus($"Synced with portal (r{_wsRev})");
            }
            catch (Exception e) { SetStatus("Portal sync failed: " + e.Message); }
            finally { _busy = false; }
        }

        // ------------------------------------------------------------------ http
        static async Task<byte[]> Get(string url) => await Send("GET", url, null);
        static async Task<byte[]> Put(string url, JObject body) => await Send("PUT", url, body);

        static async Task<byte[]> Send(string method, string url, JObject body)
        {
            using var req = new UnityWebRequest(url, method);
            if (body != null)
            {
                req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(body.ToString(Newtonsoft.Json.Formatting.None)));
                req.SetRequestHeader("Content-Type", "application/json");
            }
            req.SetRequestHeader("X-CBYC-User", PlanClient.User);
            req.downloadHandler = new DownloadHandlerBuffer();
            req.timeout = 15;
            var op = req.SendWebRequest();
            while (!op.isDone) await Task.Yield();
            if (req.result != UnityWebRequest.Result.Success)
                throw new InvalidOperationException($"{req.responseCode} {req.error}");
            return req.downloadHandler.data;
        }
    }
}
