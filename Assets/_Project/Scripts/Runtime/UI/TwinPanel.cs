using System.Linq;
using System.Text;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using TMPro;
using UnityEngine;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// World-space panel: safety banner, case provenance, structure visibility toggles (with review status and
    /// colour legend), validation warnings and the backend's volumes. Built at runtime from the loaded manifest.
    /// </summary>
    public class TwinPanel : MonoBehaviour
    {
        public TwinLoader Loader;
        public Vector2 SizeMetres = new(0.42f, 0.56f);

        RectTransform _content;
        TextMeshProUGUI _info;

        void Awake()
        {
            _content = PanelBuilder.Canvas(transform, SizeMetres);
            var banner = PanelBuilder.Text(_content, "RESEARCH PROTOTYPE - NOT FOR CLINICAL USE", 15, new Color(1f, 0.75f, 0.2f), FontStyles.Bold);
            banner.alignment = TextAlignmentOptions.Center;
            _info = PanelBuilder.Text(_content, "Loading twin...", 13, Color.white);
            if (Loader != null) Loader.Loaded += Refresh;
        }

        void OnDestroy()
        {
            if (Loader != null) Loader.Loaded -= Refresh;
        }

        void Refresh(TwinLoader loader)
        {
            PanelBuilder.ClearFrom(_content, 2);

            var m = loader.Manifest;
            var sb = new StringBuilder();
            if (m != null)
            {
                sb.AppendLine($"<b>Case</b> {m.CaseId}  <b>twin</b> v{m.TwinVersion}  ({m.Source?.Modality}, {m.Source?.Dataset})");
                sb.Append($"<size=11><color=#AAB>pipeline {m.Pipeline?.Version} - {m.Pipeline?.SegmentationModel}</color></size>");
            }
            _info.text = sb.ToString();

            PanelBuilder.Text(_content, "Structures", 13, new Color(0.7f, 0.85f, 1f), FontStyles.Bold);
            foreach (var node in loader.Structures)
            {
                var n = node;
                PanelBuilder.ToggleRow(_content, n.Id, $"{n.Label}  <size=10><color=#AAB>{ReviewText(n.ReviewStatus)}</color></size>",
                    n.BaseColor, n.Visible, v => n.Visible = v);
            }

            var warnings = (m?.Source?.ValidationWarnings ?? new()).Concat(loader.LoadErrors).ToList();
            if (warnings.Count > 0)
                PanelBuilder.Text(_content, "<b>Warnings</b>\n- " + string.Join("\n- ", warnings), 11, new Color(1f, 0.6f, 0.5f));

            if (loader.Measurements != null)
            {
                var msb = new StringBuilder("<b>Volumes</b> <size=10><color=#AAB>(backend, authoritative)</color></size>\n");
                foreach (var meas in loader.Measurements.Measurements.Where(x => x.Kind == "volume")
                             .OrderBy(x => TypeRank(loader, x.Structures[0])).Take(6))
                    msb.AppendLine($"{Label(loader, meas.Structures[0])}: <b>{meas.Value:0.0} {meas.Unit}</b>");
                PanelBuilder.Text(_content, msb.ToString().TrimEnd(), 11, new Color(0.88f, 0.92f, 0.95f));
            }
        }

        static int TypeRank(TwinLoader l, string id) =>
            l.Structures.FirstOrDefault(n => n.Id == id)?.Type switch
            {
                StructureType.Organ => 0,
                StructureType.Tumor => 1,
                StructureType.Vessel => 2,
                _ => 3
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
