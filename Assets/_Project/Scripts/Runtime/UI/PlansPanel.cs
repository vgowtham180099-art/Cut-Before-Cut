using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Rehearsal;
using CutBeforeYouCut.Twin;
using TMPro;
using UnityEngine;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// Saved plans for this twin version: show any plan on the model, compare the latest revisions side by side,
    /// and export the backend report (PDF + JSON). All numbers are the backend's stored results.
    /// </summary>
    public class PlansPanel : MonoBehaviour
    {
        public TwinLoader Loader;
        public CuttingPlaneTool Cutter;
        public ResectionPanel Resection;
        public Vector2 SizeMetres = new(0.50f, 0.66f);

        RectTransform _content;
        TextMeshProUGUI _versions, _compare, _status;
        RectTransform _planList;
        int _fixedRows;

        public CompareResponse LastComparison { get; private set; }
        public string LastReportFolder { get; private set; }

        void Awake()
        {
            _content = PanelBuilder.Canvas(transform, SizeMetres);
            PanelBuilder.Text(_content, "Plans and comparison", 16, new Color(0.75f, 0.9f, 0.5f), FontStyles.Bold);
            _versions = PanelBuilder.Text(_content, "", 11, new Color(0.7f, 0.8f, 0.9f));
            PanelBuilder.Button(_content, "refresh", "Refresh", () => _ = Refresh());
            PanelBuilder.Button(_content, "report", "Export report (PDF + JSON)", () => _ = ExportReport());
            _status = PanelBuilder.Text(_content, "", 11, new Color(1f, 0.75f, 0.4f));
            _compare = PanelBuilder.Text(_content, "", 11, new Color(0.9f, 0.94f, 0.97f));
            _planList = _content; // plan buttons are appended after the fixed rows
            _fixedRows = _content.childCount;

            if (Loader != null) Loader.Loaded += OnTwinLoaded;
            if (Resection != null) Resection.PlanSaved += OnPlanSaved;
        }

        void OnDestroy()
        {
            if (Loader != null) Loader.Loaded -= OnTwinLoaded;
            if (Resection != null) Resection.PlanSaved -= OnPlanSaved;
        }

        void OnTwinLoaded(TwinLoader loader) => _ = Refresh();
        void OnPlanSaved() => _ = Refresh();

        PlanClient Client()
        {
            if (Loader == null || Loader.Manifest == null) throw new InvalidOperationException("No twin loaded.");
            if (Loader.Source != TwinLoader.SourceKind.Server) throw new InvalidOperationException("Plans need the backend (Twin Loader source = Server).");
            return new PlanClient(Loader.ServerUrl, Loader.Manifest.CaseId, Loader.Manifest.TwinVersion);
        }

        public async Task Refresh()
        {
            PanelBuilder.ClearFrom(_planList, _fixedRows);
            try
            {
                var client = Client();
                var versions = await client.TwinVersions();
                var current = Loader.Manifest.TwinVersion;
                _versions.text = "Twin versions: " + string.Join(", ", versions.Select(v =>
                    $"v{v.TwinVersion}{(v.TwinVersion == current ? " (shown)" : "")}{(v.HasMasks ? "" : " (no masks)")}"));

                var comp = await client.Compare();
                LastComparison = comp;
                _compare.text = FormatComparison(comp);
                foreach (var row in comp.Rows)
                {
                    var r = row;
                    PanelBuilder.Button(_planList, "show_" + r.PlanId, $"Show \"{r.Name}\" (r{r.Revision})", () => _ = ShowPlan(r.PlanId));
                }
                _status.text = comp.Rows.Count == 0 ? "No saved plans yet. Use \"Save as plan\" on the resection panel." : "";
            }
            catch (Exception e)
            {
                _status.text = "Backend error: " + e.Message;
            }
        }

        public async Task ShowPlan(string planId)
        {
            try
            {
                var revisions = await Client().Revisions(planId);
                var latest = revisions.Last();
                if (!Cutter.Active) Cutter.SetActive(true);
                Cutter.SetPlaneLps(latest.Planes[0]);
                Resection.ShowStored(latest);
                _status.text = $"Showing \"{latest.Name}\" r{latest.Revision} ({revisions.Count} revision{(revisions.Count == 1 ? "" : "s")}).";
            }
            catch (Exception e)
            {
                _status.text = "Could not load plan: " + e.Message;
            }
        }

        public async Task ExportReport()
        {
            try
            {
                _status.text = "Generating report...";
                var client = Client();
                var pdf = await client.Report("pdf");
                var json = await client.Report("json");
                var dir = Path.Combine(Application.persistentDataPath, "reports");
                Directory.CreateDirectory(dir);
                var stem = $"{Loader.Manifest.CaseId}_v{Loader.Manifest.TwinVersion}_{DateTime.UtcNow:yyyyMMddTHHmmssZ}";
                File.WriteAllBytes(Path.Combine(dir, stem + ".pdf"), pdf);
                File.WriteAllBytes(Path.Combine(dir, stem + ".json"), json);
                LastReportFolder = dir;
                _status.text = $"Report saved as {stem}.pdf and .json (folder: persistent data/reports). The backend also keeps a copy and logs it.";
                Debug.Log("[PlansPanel] Report saved to " + dir);
            }
            catch (Exception e)
            {
                _status.text = "Report failed: " + e.Message;
            }
        }

        public static string FormatComparison(CompareResponse comp)
        {
            if (comp.Rows.Count == 0) return "";
            string Label(string id) => comp.Labels.TryGetValue(id, out var l) ? l : id;
            string Cell(CompareCell c) => c == null ? "-" : c.Status switch
            {
                "removed" => c.MarginToCutMm.HasValue ? $"removed {c.MarginToCutMm:0.0}mm" : "removed",
                "split by cut" => $"<color=#F96>split {Math.Floor(c.FractionResected * 100):0}%</color>",
                _ => "kept"
            };
            var sb = new StringBuilder("<b>Comparison</b> <size=10><color=#AAB>(latest revisions, backend values)</color></size>\n");
            foreach (var r in comp.Rows)
            {
                sb.AppendLine($"<b>{r.Name}</b> r{r.Revision}: remnant <b>{r.RemnantFraction:P1}</b> ({r.RemnantVolumeMl:0} mL), resected {r.ResectedVolumeMl:0} mL, {r.Planes} plane{(r.Planes == 1 ? "" : "s")}");
                sb.AppendLine("<size=10>  " + string.Join("; ", comp.TumourIds.Select(t => $"{Label(t)}: {Cell(r.Tumours.TryGetValue(t, out var c) ? c : null)}")) + "</size>");
            }
            return sb.ToString().TrimEnd();
        }
    }
}
