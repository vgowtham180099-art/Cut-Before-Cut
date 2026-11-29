using CutBeforeYouCut.Data;
using UnityEngine;

namespace CutBeforeYouCut.Twin
{
    /// <summary>One anatomical structure of the loaded twin (liver, a tumour, a vessel tree).</summary>
    public class StructureNode : MonoBehaviour
    {
        public string Id;
        public string Label;
        public StructureType Type;
        public ReviewStatus ReviewStatus;
        public Color BaseColor = Color.white;

        Renderer[] _renderers;
        Renderer[] Renderers => _renderers ??= GetComponentsInChildren<Renderer>(true);

        public bool Visible
        {
            get => gameObject.activeSelf;
            set => gameObject.SetActive(value);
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
    }
}
