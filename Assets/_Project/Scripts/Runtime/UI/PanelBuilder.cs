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
            canvasGo.AddComponent<Image>().color = new Color(0.06f, 0.08f, 0.1f, 0.88f);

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
            swatch.a = 1f;
            checkImg.color = swatch; // doubles as a colour legend

            var labelGo = new GameObject("Label", typeof(RectTransform));
            labelGo.transform.SetParent(row.transform, false);
            var lrt = (RectTransform)labelGo.transform;
            lrt.anchorMin = Vector2.zero; lrt.anchorMax = Vector2.one;
            lrt.offsetMin = new Vector2(32, 0); lrt.offsetMax = Vector2.zero;
            var t = labelGo.AddComponent<TextMeshProUGUI>();
            t.fontSize = 13;
            t.alignment = TextAlignmentOptions.MidlineLeft;
            t.text = label;
            t.raycastTarget = false;

            toggle.targetGraphic = boxImg;
            toggle.graphic = checkImg;
            toggle.isOn = isOn;
            toggle.onValueChanged.AddListener(v => onChanged(v));
            return toggle;
        }

        public static Button Button(RectTransform content, string name, string label, Action onClick)
        {
            var go = new GameObject("Button_" + name, typeof(RectTransform));
            go.transform.SetParent(content, false);
            go.AddComponent<LayoutElement>().minHeight = 30;
            var img = go.AddComponent<Image>();
            img.color = new Color(0.18f, 0.32f, 0.42f);
            var b = go.AddComponent<Button>();
            b.targetGraphic = img;
            var colors = b.colors;
            colors.highlightedColor = new Color(0.8f, 0.9f, 1f);
            colors.pressedColor = new Color(0.6f, 0.75f, 0.85f);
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
            t.raycastTarget = false;
            return b;
        }

        public static void ClearFrom(RectTransform content, int keepFirst)
        {
            for (int i = content.childCount - 1; i >= keepFirst; i--) Overlay.SafeDestroy(content.GetChild(i).gameObject);
        }
    }
}
