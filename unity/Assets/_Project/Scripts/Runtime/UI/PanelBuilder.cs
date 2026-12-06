using System;
using TMPro;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR.Interaction.Toolkit.UI;

namespace CutBeforeYouCut.UI
{
    /// <summary>Builds simple world-space XR panels (canvas, text rows, toggle rows) at runtime.</summary>
    public static class PanelBuilder
    {
        public const float PixelsPerMetre = 1000f;

        public static RectTransform Canvas(Transform parent, Vector2 sizeMetres)
        {
            var canvasGo = new GameObject("Canvas", typeof(RectTransform));
            canvasGo.transform.SetParent(parent, false);
            var canvas = canvasGo.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.WorldSpace;
            canvasGo.AddComponent<CanvasScaler>().dynamicPixelsPerUnit = 2;
            canvasGo.AddComponent<TrackedDeviceGraphicRaycaster>();
            var rt = (RectTransform)canvasGo.transform;
            rt.sizeDelta = sizeMetres * PixelsPerMetre;
            rt.localScale = Vector3.one / PixelsPerMetre;
            canvasGo.AddComponent<Image>().color = UITheme.Panel;

            var layout = canvasGo.AddComponent<VerticalLayoutGroup>();
            layout.padding = new RectOffset(16, 16, 14, 14);
            layout.spacing = 6;
            layout.childControlHeight = true;
            layout.childControlWidth = true;
            layout.childForceExpandHeight = false;
            return rt;
        }

        public static TextMeshProUGUI Text(RectTransform content, string s, float size, Color color, FontStyles style = FontStyles.Normal)
        {
            var go = new GameObject("Text", typeof(RectTransform));
            go.transform.SetParent(content, false);
            var t = go.AddComponent<TextMeshProUGUI>();
            t.text = s;
            t.fontSize = size;
            t.color = color;
            t.fontStyle = style;
            t.textWrappingMode = TextWrappingModes.Normal;
            t.raycastTarget = false;
            return t;
        }

        public static Toggle ToggleRow(RectTransform content, string name, string label, Color swatch, bool isOn, Action<bool> onChanged)
        {
            var row = new GameObject("Toggle_" + name, typeof(RectTransform));
            row.transform.SetParent(content, false);
            row.AddComponent<LayoutElement>().minHeight = 24;
            var toggle = row.AddComponent<Toggle>();

            var box = new GameObject("Box", typeof(RectTransform));
            box.transform.SetParent(row.transform, false);
            var boxRt = (RectTransform)box.transform;
            boxRt.anchorMin = boxRt.anchorMax = new Vector2(0, 0.5f);
            boxRt.sizeDelta = new Vector2(22, 22);
            boxRt.anchoredPosition = new Vector2(11, 0);
            var boxImg = box.AddComponent<Image>();
            boxImg.color = UITheme.Control;

            var check = new GameObject("Check", typeof(RectTransform));
            check.transform.SetParent(box.transform, false);
            var checkRt = (RectTransform)check.transform;
            checkRt.anchorMin = Vector2.zero; checkRt.anchorMax = Vector2.one;
            checkRt.offsetMin = new Vector2(4, 4); checkRt.offsetMax = new Vector2(-4, -4);
            var checkImg = check.AddComponent<Image>();
            swatch.a = 1f;
            checkImg.color = swatch; // doubles as a colour legend

            var labelGo = new GameObject("Label", typeof(RectTransform));
            labelGo.transform.SetParent(row.transform, false);
            var lrt = (RectTransform)labelGo.transform;
            lrt.anchorMin = Vector2.zero; lrt.anchorMax = Vector2.one;
            lrt.offsetMin = new Vector2(32, 0); lrt.offsetMax = Vector2.zero;
            var t = labelGo.AddComponent<TextMeshProUGUI>();
            t.fontSize = 13;
            t.color = UITheme.Text;
            t.alignment = TextAlignmentOptions.MidlineLeft;
            t.text = label;
            t.raycastTarget = false;

            toggle.targetGraphic = boxImg;
            toggle.graphic = checkImg;
            toggle.isOn = isOn;
            toggle.onValueChanged.AddListener(v => onChanged(v));
            return toggle;
        }

        /// <summary>A layer row: visibility toggle with colour swatch, opacity slider and a small select button.</summary>
        public static (Toggle toggle, Slider slider, Button select) LayerRow(RectTransform content, string name, string label, Color swatch,
            bool isOn, float opacity, Action<bool> onVisible, Action<float> onOpacity, Action onSelect)
        {
            var toggle = ToggleRow(content, name, label, swatch, isOn, onVisible);
            var rowRt = (RectTransform)toggle.transform;
            ((RectTransform)toggle.transform.Find("Label")).offsetMax = new Vector2(-150, 0);

            var sGo = new GameObject("Opacity", typeof(RectTransform));
            sGo.transform.SetParent(rowRt, false);
            var srt = (RectTransform)sGo.transform;
            srt.anchorMin = srt.anchorMax = new Vector2(1, 0.5f);
            srt.sizeDelta = new Vector2(96, 16);
            srt.anchoredPosition = new Vector2(-48 - 30, 0);
            var bg = new GameObject("Background", typeof(RectTransform));
            bg.transform.SetParent(sGo.transform, false);
            var bgRt = (RectTransform)bg.transform;
            bgRt.anchorMin = new Vector2(0, 0.35f); bgRt.anchorMax = new Vector2(1, 0.65f); bgRt.offsetMin = bgRt.offsetMax = Vector2.zero;
            bg.AddComponent<Image>().color = UITheme.Control;
            var fillArea = new GameObject("Fill Area", typeof(RectTransform));
            fillArea.transform.SetParent(sGo.transform, false);
            var faRt = (RectTransform)fillArea.transform;
            faRt.anchorMin = new Vector2(0, 0.35f); faRt.anchorMax = new Vector2(1, 0.65f); faRt.offsetMin = new Vector2(0, 0); faRt.offsetMax = new Vector2(-8, 0);
            var fill = new GameObject("Fill", typeof(RectTransform));
            fill.transform.SetParent(fillArea.transform, false);
            fill.AddComponent<Image>().color = UITheme.Primary;
            var fRt = (RectTransform)fill.transform;
            fRt.anchorMin = Vector2.zero; fRt.anchorMax = new Vector2(0, 1); fRt.offsetMin = fRt.offsetMax = Vector2.zero; fRt.sizeDelta = new Vector2(8, 0);
            var handleArea = new GameObject("Handle Slide Area", typeof(RectTransform));
            handleArea.transform.SetParent(sGo.transform, false);
            var haRt = (RectTransform)handleArea.transform;
            haRt.anchorMin = Vector2.zero; haRt.anchorMax = Vector2.one; haRt.offsetMin = new Vector2(8, 0); haRt.offsetMax = new Vector2(-8, 0);
            var handle = new GameObject("Handle", typeof(RectTransform));
            handle.transform.SetParent(handleArea.transform, false);
            var hImg = handle.AddComponent<Image>();
            hImg.color = Color.white;
            ((RectTransform)handle.transform).sizeDelta = new Vector2(14, 0);
            var outline = handle.AddComponent<Outline>();
            outline.effectColor = UITheme.Primary; outline.effectDistance = new Vector2(1.5f, 1.5f);
            var slider = sGo.AddComponent<Slider>();
            slider.fillRect = fRt; slider.handleRect = (RectTransform)handle.transform; slider.targetGraphic = hImg;
            slider.direction = Slider.Direction.LeftToRight;
            slider.minValue = 0f; slider.maxValue = 1f;
            slider.SetValueWithoutNotify(opacity);
            slider.onValueChanged.AddListener(v => onOpacity(v));

            var b = new GameObject("Select", typeof(RectTransform));
            b.transform.SetParent(rowRt, false);
            var brt = (RectTransform)b.transform;
            brt.anchorMin = brt.anchorMax = new Vector2(1, 0.5f);
            brt.sizeDelta = new Vector2(24, 22);
            brt.anchoredPosition = new Vector2(-14, 0);
            var bi = b.AddComponent<Image>();
            bi.color = UITheme.Control;
            var btn = b.AddComponent<Button>();
            btn.targetGraphic = bi;
            btn.onClick.AddListener(() => onSelect());
            var lg = new GameObject("Label", typeof(RectTransform));
            lg.transform.SetParent(b.transform, false);
            var lrt = (RectTransform)lg.transform;
            lrt.anchorMin = Vector2.zero; lrt.anchorMax = Vector2.one; lrt.offsetMin = lrt.offsetMax = Vector2.zero;
            var t = lg.AddComponent<TextMeshProUGUI>();
            t.text = "i"; t.fontSize = 13; t.fontStyle = FontStyles.Bold; t.color = UITheme.Primary;
            t.alignment = TextAlignmentOptions.Center; t.raycastTarget = false;
            return (toggle, slider, btn);
        }

        public static Button Button(RectTransform content, string name, string label, Action onClick)
        {
            var go = new GameObject("Button_" + name, typeof(RectTransform));
            go.transform.SetParent(content, false);
            go.AddComponent<LayoutElement>().minHeight = 30;
            var img = go.AddComponent<Image>();
            img.color = UITheme.Primary;
            var b = go.AddComponent<Button>();
            b.targetGraphic = img;
            var colors = b.colors;
            colors.highlightedColor = new Color(1.25f, 1.25f, 1.25f);
            colors.pressedColor = new Color(0.7f, 0.7f, 0.75f);
            b.colors = colors;
            b.onClick.AddListener(() => onClick());

            var labelGo = new GameObject("Label", typeof(RectTransform));
            labelGo.transform.SetParent(go.transform, false);
            var lrt = (RectTransform)labelGo.transform;
            lrt.anchorMin = Vector2.zero; lrt.anchorMax = Vector2.one;
            lrt.offsetMin = lrt.offsetMax = Vector2.zero;
            var t = labelGo.AddComponent<TextMeshProUGUI>();
            t.text = label;
            t.fontSize = 13;
            t.alignment = TextAlignmentOptions.Center;
            t.color = Color.white;
            t.fontStyle = FontStyles.Bold;
            t.raycastTarget = false;
            return b;
        }

        public static void ClearFrom(RectTransform content, int keepFirst)
        {
            for (int i = content.childCount - 1; i >= keepFirst; i--) Overlay.SafeDestroy(content.GetChild(i).gameObject);
        }
    }
}
