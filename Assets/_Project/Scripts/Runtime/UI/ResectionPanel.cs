using System;
using System.Linq;
using System.Text;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Rehearsal;
using CutBeforeYouCut.Twin;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// Virtual resection panel: toggle the cutting plane, compute or save the plan on the backend, and show the
    /// backend's results. Results are marked stale as soon as the plane moves. No recommendation is made.
    /// </summary>
    public class ResectionPanel : MonoBehaviour
    {
        public TwinLoader Loader;
        public CuttingPlaneTool Cutter;
        public Vector2 SizeMetres = new(0.52f, 0.62f);

        RectTransform _content;
        TextMeshProUGUI _status, _results, _plans;
        Button _compute, _save;
        ResectionResult _last;
        bool _stale = true, _busy;
        int _planCounter;

        /// <summary>Raised after a plan is saved on the backend.</summary>
        public event Action PlanSaved;

        /// <summary>Shows a stored (saved) result for the plane currently placed from that plan.</summary>
        public void ShowStored(PlanDoc plan)
        {
            _last = plan.Results;
            _stale = false;
            _status.text = $"Showing saved plan \"{plan.Name}\" (revision {plan.Revision})" +
                           (plan.Planes.Count > 1 ? $"; {plan.Planes.Count} planes, the preview shows the first." : ".");
            _results.text = Format(plan.Results, plan.ComputeMs);
        }

        /// <summary>Shows the cutting-plane toggle state without triggering it (the plane was changed remotely).</summary>
        public void SetCutToggle(bool on)
        {
            var t = _content != null ? _content.Find("Toggle_cut")?.GetComponent<Toggle>() : null;
            if (t != null) t.SetIsOnWithoutNotify(on);
            MarkStale();
        }

        public ResectionResult LastResult => _last;
        public bool IsStale => _stale;
        public bool IsBusy => _busy;

        void Awake()
        {
            _content = PanelBuilder.Canvas(transform, SizeMetres);
            PanelBuilder.Text(_content, "Virtual resection", 16, CuttingPlaneTool.ResectedSideColor, FontStyles.Bold);
            PanelBuilder.Text(_content, "<size=10><color=#5B6B7F>Hypothetical plan for rehearsal. Volumes are computed by the backend on the reviewed masks; the cut shown on the model is a visual preview.</color></size>", 11, UITheme.Text);
            PanelBuilder.ToggleRow(_content, "cut", "Cutting plane (grab the cyan plane to move it)", CuttingPlaneTool.PlaneColor, false,
                v => { Cutter.SetActive(v); MarkStale(); });
            _compute = PanelBuilder.Button(_content, "compute", "Compute volumes (backend)", () => _ = Compute(false));
            _save = PanelBuilder.Button(_content, "save", "Save as plan", () => _ = Compute(true));
            PanelBuilder.Button(_content, "reset", "Reset plane", () => { Cutter.ResetPlane(); MarkStale(); });
            _status = PanelBuilder.Text(_content, "", 11, UITheme.Warning);
            _results = PanelBuilder.Text(_content, "", 12, UITheme.Text);
            _plans = PanelBuilder.Text(_content, "", 11, UITheme.Muted);

            if (Cutter != null) Cutter.Moved += MarkStale;
            if (Loader != null) Loader.Loaded += OnTwinLoaded;
        }

        void OnTwinLoaded(TwinLoader loader)
        {
            _last = null;
            _results.text = "";
            MarkStale();
            _ = RefreshPlans();
        }

        void OnDestroy()
        {
            if (Cutter != null) Cutter.Moved -= MarkStale;
            if (Loader != null) Loader.Loaded -= OnTwinLoaded;
        }

        void MarkStale()
        {
            _stale = true;
            if (_last != null) _status.text = "Plane moved: results below are for the previous position. Compute again.";
        }

        PlanClient Client()
        {
            if (Loader == null || Loader.Manifest == null) throw new InvalidOperationException("No twin loaded.");
            if (Loader.Source != TwinLoader.SourceKind.Server) throw new InvalidOperationException("Volumes need the backend (set Twin Loader source to Server).");
            return new PlanClient(Loader.ServerUrl, Loader.Manifest.CaseId, Loader.Manifest.TwinVersion);
        }

        public async System.Threading.Tasks.Task Compute(bool save)
        {
            if (_busy) return;
            if (!Cutter.Active || Cutter.Gizmo == null) { _status.text = "Turn on the cutting plane first (and wait for the twin to load)."; return; }
            _busy = true;
            _compute.interactable = _save.interactable = false;
            _status.text = save ? "Saving plan..." : "Computing on backend...";
            try
            {
                var client = Client();
                var plane = Cutter.CurrentPlaneLps();
                ResectionResult r;
                double ms;
                if (save)
                {
                    var doc = await client.Save(new SavePlanRequest { Name = $"Plan {++_planCounter}", Planes = { plane } });
                    r = doc.Results; ms = doc.ComputeMs;
                    _status.text = $"Saved \"{doc.Name}\" (id {doc.PlanId}, revision {doc.Revision}).";
                    await RefreshPlans();
                    PlanSaved?.Invoke();
                }
                else
                {
                    var resp = await client.Evaluate(new EvaluateRequest { Planes = { plane } });
                    r = resp.Results; ms = resp.ComputeMs;
                    _status.text = "";
                }
                _last = r;
                _stale = false;
                _results.text = Format(r, ms);
            }
            catch (Exception e)
            {
                _status.text = "Backend error: " + e.Message;
                Debug.LogWarning("[ResectionPanel] " + e);
            }
            finally
            {
                _busy = false;
                _compute.interactable = _save.interactable = true;
            }
        }

        async System.Threading.Tasks.Task RefreshPlans()
        {
            try
            {
                var list = await Client().List();
                _plans.text = list.Count == 0 ? "" : "<b>Saved plans</b>\n" + string.Join("\n", list.Select(p =>
                    $"{p.Name} (r{p.Revision}): resected {p.ResectedVolumeMl:0} mL, remnant {p.RemnantFraction:P0}"));
            }
            catch (Exception) { _plans.text = ""; }
        }

        string Format(ResectionResult r, double ms)
        {
            var sb = new StringBuilder();
            sb.AppendLine($"Resected <b>{r.ResectedVolumeMl:0.0} mL</b>   Remnant <b>{r.RemnantVolumeMl:0.0} mL ({r.RemnantFraction:P1})</b>");
            sb.AppendLine($"<size=10><color=#5B6B7F>of {r.TotalVolumeMl:0.0} mL {Label(r.TargetStructure)}</color></size>");
            foreach (var t in r.Tumours)
            {
                var margin = t.MarginToCutMm.HasValue ? $", {t.MarginToCutMm:0.0} mm from cut" : "";
                sb.AppendLine($"{Label(t.Structure)}: {t.Status}{(t.Status == "split by cut" ? $" ({Math.Floor(t.FractionResected * 1000) / 10:0.0}% on removed side)" : "")}{margin}");
            }
            if (r.TransectedVessels.Count > 0)
                sb.AppendLine("Cut crosses: " + string.Join(", ", r.TransectedVessels.Select(v => Label(v.Structure))));
            foreach (var w in r.Warnings) sb.AppendLine($"<color=#B54708>{w}</color>");
            sb.Append($"<size=10><color=#5B6B7F>{r.Method} v{r.MethodVersion}; {ms:0} ms</color></size>");
            return sb.ToString();
        }

        string Label(string id) => TwinPanel.Label(Loader, id);
    }
}
