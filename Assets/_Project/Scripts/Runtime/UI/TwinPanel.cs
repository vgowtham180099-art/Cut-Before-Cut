using System.Linq;
using System.Text;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using TMPro;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR.Interaction.Toolkit.UI;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// World-space panel: safety banner, case provenance, structure visibility toggles (with review status and
    /// colour legend), validation warnings and the backend's authoritative measurements. Built at runtime so it
    /// always reflects the loaded manifest.
    /// </summary>
    public class TwinPanel : MonoBehaviour
    {
        public TwinLoader Loader;
        public Vector2 SizeMetres = new(0.42f, 0.56f);
        const float PixelsPerMetre = 1000f; // canvas units are mm-ish for readable font sizes

        RectTransform _content;
        TextMeshProUGUI _info;

        void Awake()
        {
            BuildCanvas();
            if (Loader != null) Loader.Loaded += Refresh;
        }

        void OnDestroy()
        {
            if (Loader != null) Loader.Loaded -= Refresh;
        }

        void BuildCanvas()
        {
            var canvasGo = new GameObject("Canvas", typeof(RectTransform));
            canvasGo.transform.SetParent(transform, false);
            var canvas = canvasGo.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.WorldSpace;
            canvasGo.AddComponent<CanvasScaler>().dynamicPixelsPerUnit = 2;
            canvasGo.AddComponent<TrackedDeviceGraphicRaycaster>();
            var rt = (RectTransform)canvasGo.transform;
            rt.sizeDelta = SizeMetres * PixelsPerMetre;
            rt.localScale = Vector3.one / PixelsPerMetre;

            var bg = canvasGo.AddComponent<Image>();
            bg.color = new Color(0.06f, 0.08f, 0.1f, 0.88f);

            var layout = canvasGo.AddComponent<VerticalLayoutGroup>();
            layout.padding = new RectOffset(16, 16, 14, 14);
            layout.spacing = 6;
            layout.childControlHeight = true;
            layout.childControlWidth = true;
            layout.childForceExpandHeight = false;
            _content = rt;

            var banner = Text("RESEARCH PROTOTYPE - NOT FOR CLINICAL USE", 15, new Color(1f, 0.75f, 0.2f), FontStyles.Bold);
            banner.alignment = TextAlignmentOptions.Center;
            _info = Text("Loading twin...", 13, Color.white);
        }

        TextMeshProUGUI Text(string s, float size, Color color, FontStyles style = FontStyles.Normal)
        {
            var go = new GameObject("Text", typeof(RectTransform));
            go.transform.SetParent(_content, false);
            var t = go.AddComponent<TextMeshProUGUI>();
            t.text = s;
            t.fontSize = size;
            t.color = color;
            t.fontStyle = style;
            t.textWrappingMode = TextWrappingModes.Normal;
            t.raycastTarget = false;
            return t;
        }

        void Refresh(TwinLoader loader)
        {
            // remove old toggles (keep banner + info)
            for (int i = _content.childCount - 1; i >= 2; i--) Destroy(_content.GetChild(i).gameObject);

            var m = loader.Manifest;
            var sb = new StringBuilder();
            if (m != null)
            {
                sb.AppendLine($"<b>Case</b> {m.CaseId}  <b>twin</b> v{m.TwinVersion}  ({m.Source?.Modality}, {m.Source?.Dataset})");
                sb.Append($"<size=11><color=#AAB>pipeline {m.Pipeline?.Version} - {m.Pipeline?.SegmentationModel}</color></size>");
            }
            _info.text = sb.ToString();

            Text("Structures", 13, new Color(0.7f, 0.85f, 1f), FontStyles.Bold);
            foreach (var node in loader.Structures) AddToggle(node);

            var warnings = (m?.Source?.ValidationWarnings ?? new()).Concat(loader.LoadErrors).ToList();
            if (warnings.Count > 0)
                Text("<b>Warnings</b>\n- " + string.Join("\n- ", warnings), 11, new Color(1f, 0.6f, 0.5f));

            if (loader.Measurements != null)
            {
                var msb = new StringBuilder("<b>Measurements</b> <size=10><color=#AAB>(backend, authoritative)</color></size>\n");
                foreach (var meas in loader.Measurements.Measurements.Where(x => x.Kind == "volume")
                             .OrderBy(x => TypeRank(loader, x.Structures[0])).Take(4))
                    msb.AppendLine($"{Label(loader, meas.Structures[0])} volume: <b>{meas.Value:0.0} {meas.Unit}</b>");
                foreach (var meas in loader.Measurements.Measurements.Where(x => x.Kind != "volume").OrderBy(x => x.Value).Take(5))
                    msb.AppendLine($"{Label(loader, meas.Structures[0])} to {Label(loader, meas.Structures[1])}: <b>{meas.Value:0.0} {meas.Unit}</b>" +
                                   (meas.Warnings is { Count: > 0 } ? " <color=#F96>(!)</color>" : ""));
                Text(msb.ToString().TrimEnd(), 11, new Color(0.88f, 0.92f, 0.95f));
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

        static string Label(TwinLoader l, string id) => l.Structures.FirstOrDefault(n => n.Id == id)?.Label ?? id;

        void AddToggle(StructureNode node)
        {
            var row = new GameObject("Toggle_" + node.Id, typeof(RectTransform));
            row.transform.SetParent(_content, false);
            row.AddComponent<LayoutElement>().minHeight = 26;
            var toggle = row.AddComponent<Toggle>();

            var box = new GameObject("Box", typeof(RectTransform));
            box.transform.SetParent(row.transform, false);
            var boxRt = (RectTransform)box.transform;
            boxRt.anchorMin = boxRt.anchorMax = new Vector2(0, 0.5f);
            boxRt.sizeDelta = new Vector2(22, 22);
            boxRt.anchoredPosition = new Vector2(11, 0);
            var boxImg = box.AddComponent<Image>();
            boxImg.color = new Color(0.25f, 0.28f, 0.32f);

            var check = new GameObject("Check", typeof(RectTransform));
            check.transform.SetParent(box.transform, false);
            var checkRt = (RectTransform)check.transform;
            checkRt.anchorMin = Vector2.zero; checkRt.anchorMax = Vector2.one;
            checkRt.offsetMin = new Vector2(4, 4); checkRt.offsetMax = new Vector2(-4, -4);
            var checkImg = check.AddComponent<Image>();
            var c = node.BaseColor; c.a = 1f;
            checkImg.color = c; // doubles as the colour legend

            var label = new GameObject("Label", typeof(RectTransform));
            label.transform.SetParent(row.transform, false);
            var lrt = (RectTransform)label.transform;
            lrt.anchorMin = new Vector2(0, 0); lrt.anchorMax = new Vector2(1, 1);
            lrt.offsetMin = new Vector2(32, 0); lrt.offsetMax = Vector2.zero;
            var t = label.AddComponent<TextMeshProUGUI>();
            t.fontSize = 13;
            t.alignment = TextAlignmentOptions.MidlineLeft;
            t.text = $"{node.Label}  <size=10><color=#AAB>{ReviewText(node.ReviewStatus)}</color></size>";
            t.raycastTarget = false;

            toggle.targetGraphic = boxImg;
            toggle.graphic = checkImg;
            toggle.isOn = node.Visible;
            toggle.onValueChanged.AddListener(v => node.Visible = v);
        }

        static string ReviewText(ReviewStatus s) => s switch
        {
            ReviewStatus.Reviewed => "reviewed",
            ReviewStatus.InReview => "in review",
            ReviewStatus.Rejected => "REJECTED",
            _ => "AI, unreviewed"
        };
    }
}
