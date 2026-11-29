using System.Linq;
using System.Text;
using CutBeforeYouCut.Interaction;
using CutBeforeYouCut.RiskRadar;
using CutBeforeYouCut.Twin;
using TMPro;
using UnityEngine;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// Risk Radar panel: lists the backend's closest distances with method and warnings, toggles the 3D lines,
    /// and turns the preview ruler on and off. Measurements are presented for professional review only.
    /// </summary>
    public class RiskRadarPanel : MonoBehaviour
    {
        public TwinLoader Loader;
        public RiskRadarView Radar;
        public RulerTool Ruler;
        public Vector2 SizeMetres = new(0.40f, 0.52f);

        RectTransform _content;
        TextMeshProUGUI _list, _ruler;

        void Awake()
        {
            _content = PanelBuilder.Canvas(transform, SizeMetres);
            PanelBuilder.Text(_content, "Risk Radar", 16, new Color(0.3f, 0.9f, 1f), FontStyles.Bold);
            PanelBuilder.Text(_content, "<size=10><color=#AAB>Geometric distances for professional review. Not a risk assessment or recommendation.</color></size>", 11, Color.white);
            PanelBuilder.ToggleRow(_content, "radar", "Show distance lines (within filter)", Radar != null ? Radar.GapColor : Color.cyan,
                Radar == null || Radar.Visible, v => { if (Radar) Radar.SetVisible(v); });
            PanelBuilder.ToggleRow(_content, "ruler", "Ruler (preview, trigger on surface)", RulerTool.PreviewColor,
                Ruler != null && Ruler.Active, v => { if (Ruler) Ruler.SetActive(v); });
            _ruler = PanelBuilder.Text(_content, "", 12, RulerTool.PreviewColor);
            _list = PanelBuilder.Text(_content, "Loading...", 11, new Color(0.88f, 0.92f, 0.95f));

            if (Loader != null) Loader.Loaded += Refresh;
            if (Ruler != null) Ruler.Changed += OnRuler;
        }

        void OnDestroy()
        {
            if (Loader != null) Loader.Loaded -= Refresh;
            if (Ruler != null) Ruler.Changed -= OnRuler;
        }

        void OnRuler(float? mm) =>
            _ruler.text = mm.HasValue ? $"Ruler: <b>{mm:0.0} mm</b>  <i>(preview, not saved or reported)</i>" : "";

        void Refresh(TwinLoader loader)
        {
            if (loader.Measurements == null) { _list.text = "No measurements available."; return; }
            float within = Radar != null ? Radar.ShowWithinMm : 10f;
            var all = loader.Measurements.Measurements.Where(m => m.Kind is "min_distance" or "surface_margin")
                .OrderBy(m => m.Value).ToList();
            var sb = new StringBuilder();
            sb.AppendLine($"<b>Closest distances</b> <size=10><color=#AAB>(backend; lines shown up to {within:0} mm)</color></size>");
            foreach (var m in all.Take(10))
            {
                var a = TwinPanel.Label(loader, m.Structures[0]);
                var b = TwinPanel.Label(loader, m.Structures[1]);
                var flag = m.Warnings is { Count: > 0 }
                    ? $" <color=#F96>({(m.Kind == "surface_margin" ? "at capsule" : "contact")})</color>"
                    : "";
                sb.AppendLine($"{a} - {b}: <b>{m.Value:0.0} mm</b>{flag}");
            }
            if (all.Count > 10) sb.AppendLine($"<color=#AAB>... {all.Count - 10} more</color>");
            if (all.Any(m => m.Warnings is { Count: > 0 }))
                sb.AppendLine("<size=10><color=#F96>contact = masks touch or overlap; at capsule = tumour reaches the liver surface</color></size>");
            var first = all.FirstOrDefault();
            if (first != null)
                sb.Append($"<size=10><color=#AAB>method: {first.Method} v{first.MethodVersion}</color></size>");
            _list.text = sb.ToString();
        }
    }
}
