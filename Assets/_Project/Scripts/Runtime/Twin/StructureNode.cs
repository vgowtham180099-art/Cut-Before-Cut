using CutBeforeYouCut.Data;
using UnityEngine;

namespace CutBeforeYouCut.Twin
{
    /// <summary>One anatomical structure of the loaded twin (liver, a tumour, a vessel tree, a liver segment).</summary>
    public class StructureNode : MonoBehaviour
    {
        public string Id;
        public string Label;
        public StructureType Type;
        public ReviewStatus ReviewStatus;
        public Color BaseColor = Color.white;
        public float DefaultOpacity = 1f;

        Renderer[] _renderers;
        Renderer[] Renderers => _renderers ??= GetComponentsInChildren<Renderer>(true);
        Material _material;
        float _opacity = 1f;
        bool _selected;

        public Material Material => _material;

        /// <summary>Creates this node's anatomy material and assigns it to every mesh of the structure.</summary>
        public void InitMaterial(Shader anatomyShader, float opacity)
        {
            _material = new Material(anatomyShader) { name = $"Anatomy_{Id}" };
            _material.SetColor("_BaseColor", new Color(BaseColor.r, BaseColor.g, BaseColor.b, 1f));
            // vessels and tumours read better with a tighter highlight than the broad organ surface
            _material.SetFloat("_Smoothness", Type == StructureType.Vessel ? 72f : Type == StructureType.Tumor ? 56f : 36f);
            _material.SetFloat("_RimStrength", Type == StructureType.Organ ? 0.5f : 0.3f);
            foreach (var r in Renderers) r.sharedMaterial = _material;
            DefaultOpacity = opacity;
            Opacity = opacity;
        }

        public bool Visible
        {
            get => gameObject.activeSelf;
            set => gameObject.SetActive(value);
        }

        /// <summary>0 to 1. Below about 1 the structure is drawn translucent (no depth write) so structures inside show through.</summary>
        public float Opacity
        {
            get => _opacity;
            set
            {
                _opacity = Mathf.Clamp01(value);
                if (_material == null) return;
                bool translucent = _opacity < 0.995f;
                _material.SetFloat("_Opacity", _opacity);
                _material.SetFloat("_SrcBlend", translucent ? (float)UnityEngine.Rendering.BlendMode.SrcAlpha : (float)UnityEngine.Rendering.BlendMode.One);
                _material.SetFloat("_DstBlend", translucent ? (float)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha : (float)UnityEngine.Rendering.BlendMode.Zero);
                _material.SetFloat("_ZWrite", translucent ? 0f : 1f);
                _material.renderQueue = translucent ? 3000 : 2000;
                _material.SetOverrideTag("RenderType", translucent ? "Transparent" : "Opaque");
            }
        }

        /// <summary>Highlight used for the selected structure.</summary>
        public bool Selected
        {
            get => _selected;
            set
            {
                _selected = value;
                if (_material != null) _material.SetColor("_Glow", value ? new Color(0.05f, 0.25f, 0.55f, 0f) : Color.clear);
            }
        }

        /// <summary>Closed meshes get Cull Back when a solid cap fills the cut; otherwise both sides are drawn.</summary>
        public void SetCulling(bool backfaceCull)
        {
            if (_material != null) _material.SetFloat("_Cull", backfaceCull ? (float)UnityEngine.Rendering.CullMode.Back : (float)UnityEngine.Rendering.CullMode.Off);
        }

        public Bounds LocalBounds(Transform space)
        {
            var b = new Bounds();
            bool first = true;
            foreach (var r in Renderers)
            {
                if (r is not MeshRenderer mr) continue;
                var mf = mr.GetComponent<MeshFilter>();
                if (mf == null || mf.sharedMesh == null) continue;
                var mb = mf.sharedMesh.bounds;
                // transform the 8 corners into the requested space
                for (int i = 0; i < 8; i++)
                {
                    var c = mb.center + Vector3.Scale(mb.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
                    var p = space.InverseTransformPoint(mf.transform.TransformPoint(c));
                    if (first) { b = new Bounds(p, Vector3.zero); first = false; } else b.Encapsulate(p);
                }
            }
            return b;
        }

        void OnDestroy()
        {
            if (_material != null) Destroy(_material);
        }
    }
}
