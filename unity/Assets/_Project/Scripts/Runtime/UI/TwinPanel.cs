using System.Collections.Generic;
using System.Linq;
using System.Text;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// World-space panel: safety banner, case provenance, structure visibility toggles (with review status and
    /// colour legend), validation warnings and the backend's volumes. Built at runtime from the loaded manifest.
    /// </summary>
    public class TwinPanel : MonoBehaviour
    {
        public TwinLoader Loader;
        public Vector2 SizeMetres = new(0.48f, 0.68f);

        RectTransform _content;
        TextMeshProUGUI _info, _selInfo;
        readonly Dictionary<string, (Toggle toggle, Slider slider)> _rows = new();

        void Awake()
        {
            SizeMetres = Vector2.Max(SizeMetres, new Vector2(0.48f, 0.68f)); // older scenes serialised a smaller panel
            _content = PanelBuilder.Canvas(transform, SizeMetres);
            var banner = PanelBuilder.Text(_content, "RESEARCH PROTOTYPE - NOT FOR CLINICAL USE", 15, UITheme.Warning, FontStyles.Bold);
            banner.alignment = TextAlignmentOptions.Center;
            _info = PanelBuilder.Text(_content, "Loading twin...", 13, UITheme.Text);
            if (Loader != null) { Loader.Loaded += Refresh; Loader.SelectionChanged += OnSelection; }
        }

        void OnDestroy()
        {
            if (Loader != null) { Loader.Loaded -= Refresh; Loader.SelectionChanged -= OnSelection; }
        }

        void Refresh(TwinLoader loader)
        {
            PanelBuilder.ClearFrom(_content, 2);
            _rows.Clear();

            var m = loader.Manifest;
            var sb = new StringBuilder();
            if (m != null)
            {
                sb.AppendLine($"<b>Case</b> {m.CaseId}  <b>twin</b> v{m.TwinVersion}  ({m.Source?.Modality}, {m.Source?.Dataset})");
                sb.Append($"<size=11><color=#5B6B7F>pipeline {m.Pipeline?.Version} - {m.Pipeline?.SegmentationModel}</color></size>");
            }
            _info.text = sb.ToString();

            PanelBuilder.Text(_content, "Structures  <size=10><color=#5B6B7F>visibility, opacity, (i) = details</color></size>", 13, UITheme.Primary, FontStyles.Bold);
            foreach (var node in loader.Structures)
            {
                var n = node;
                var row = PanelBuilder.LayerRow(_content, n.Id, $"{n.Label}  <size=9><color=#5B6B7F>{ReviewText(n.ReviewStatus)}</color></size>",
                    n.BaseColor, n.Visible, n.Opacity, v => n.Visible = v, o => n.Opacity = o,
                    () => loader.Select(loader.SelectedId == n.Id ? null : n.Id));
                _rows[n.Id] = (row.toggle, row.slider);
            }
            _selInfo = PanelBuilder.Text(_content, "", 11, UITheme.Text);
            OnSelection(loader.SelectedId);

            var warnings = (m?.Source?.ValidationWarnings ?? new()).Concat(loader.LoadErrors).ToList();
            if (warnings.Count > 0)
                PanelBuilder.Text(_content, "<b>Warnings</b>\n- " + string.Join("\n- ", warnings), 11, UITheme.Warning);

            if (loader.Measurements != null)
            {
                var msb = new StringBuilder("<b>Volumes</b> <size=10><color=#5B6B7F>(backend, authoritative)</color></size>\n");
                foreach (var meas in loader.Measurements.Measurements.Where(x => x.Kind == "volume")
                             .OrderBy(x => TypeRank(loader, x.Structures[0])).Take(6))
                    msb.AppendLine($"{Label(loader, meas.Structures[0])}: <b>{meas.Value:0.0} {meas.Unit}</b>");
                PanelBuilder.Text(_content, msb.ToString().TrimEnd(), 11, UITheme.Text);
            }
        }

        /// <summary>Re-reads visibility and opacity from the structures (after the shared workspace changed them).</summary>
        public void SyncFromNodes()
        {
            if (Loader == null) return;
            foreach (var n in Loader.Structures)
                if (n != null && _rows.TryGetValue(n.Id, out var r)) { r.toggle.SetIsOnWithoutNotify(n.Visible); r.slider.SetValueWithoutNotify(n.Opacity); }
        }

        void OnSelection(string id)
        {
            if (_selInfo == null) return;
            var n = id == null ? null : Loader.Structures.FirstOrDefault(x => x.Id == id);
            if (n == null) { _selInfo.text = "<size=10><color=#5B6B7F>Select a structure with (i) to see its details.</color></size>"; return; }
            var vol = Loader.Measurements?.Measurements.FirstOrDefault(m => m.Kind == "volume" && m.Structures.Count > 0 && m.Structures[0] == id);
            var sb = new StringBuilder($"<b>{n.Label}</b>  <size=10>{n.Type}, {ReviewText(n.ReviewStatus)}</size>");
            if (vol != null) sb.Append($"\nVolume <b>{vol.Value:0.0} {vol.Unit}</b> <size=10><color=#5B6B7F>(backend)</color></size>");
            _selInfo.text = sb.ToString();
        }

        static int TypeRank(TwinLoader l, string id) =>
            l.Structures.FirstOrDefault(n => n.Id == id)?.Type switch
            {
                StructureType.Organ => 0,
                StructureType.Tumor => 1,
                StructureType.Vessel => 2,
                StructureType.Segment => 3,
                _ => 4
            };

        public static string Label(TwinLoader l, string id) => l.Structures.FirstOrDefault(n => n.Id == id)?.Label ?? id;

        static string ReviewText(ReviewStatus s) => s switch
        {
            ReviewStatus.Reviewed => "reviewed",
            ReviewStatus.InReview => "in review",
            ReviewStatus.Rejected => "REJECTED",
            _ => "AI, unreviewed"
        };
    }
}
