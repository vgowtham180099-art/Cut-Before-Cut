using TMPro;
using UnityEngine;

namespace CutBeforeYouCut.UI
{
    /// <summary>Small factory for the lines, dots and labels drawn over the twin.</summary>
    public static class Overlay
    {
        static Material _mat;

        static Material Mat
        {
            get
            {
                if (_mat == null)
                {
                    // Sprites/Default is always included in builds and renders unlit vertex colour.
                    _mat = new Material(Shader.Find("Sprites/Default")) { renderQueue = 3100 };
                }
                return _mat;
            }
        }

        /// <summary>Destroy that also works in edit mode (tests, editor scripts).</summary>
        public static void SafeDestroy(Object o)
        {
            if (o == null) return;
            if (Application.isPlaying) Object.Destroy(o); else Object.DestroyImmediate(o);
        }

        public static LineRenderer Line(Transform parent, string name, Vector3 a, Vector3 b, Color color, float widthMetres)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var lr = go.AddComponent<LineRenderer>();
            lr.useWorldSpace = false;
            lr.positionCount = 2;
            lr.SetPosition(0, a);
            lr.SetPosition(1, b);
            lr.widthMultiplier = widthMetres;
            lr.sharedMaterial = Mat;
            lr.startColor = lr.endColor = color;
            lr.numCapVertices = 4;
            lr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return lr;
        }

        public static GameObject Dot(Transform parent, string name, Vector3 localPos, Color color, float diameterMetres)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            go.name = name;
            SafeDestroy(go.GetComponent<Collider>());
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localScale = Vector3.one * diameterMetres;
            var r = go.GetComponent<MeshRenderer>();
            r.sharedMaterial = Mat;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            var block = new MaterialPropertyBlock();
            block.SetColor("_Color", color);
            r.SetPropertyBlock(block);
            return go;
        }

        public static TextMeshPro Label(Transform parent, string name, Vector3 localPos, string text, Color color, float fontSize)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            var t = go.AddComponent<TextMeshPro>();
            t.text = text;
            t.fontSize = fontSize;
            t.color = color;
            t.alignment = TextAlignmentOptions.Center;
            t.outlineWidth = 0.25f;
            t.outlineColor = Color.black;
            t.rectTransform.sizeDelta = new Vector2(0.12f, 0.03f);
            t.textWrappingMode = TextWrappingModes.NoWrap;
            t.sortingOrder = 10;
            go.AddComponent<Billboard>();
            return t;
        }
    }
}
