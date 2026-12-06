using System;
using System.Collections.Generic;
using System.Linq;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using CutBeforeYouCut.UI;
using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit.Interactables;
using UnityEngine.XR.Interaction.Toolkit.Transformers;

namespace CutBeforeYouCut.Rehearsal
{
    /// <summary>
    /// A grabbable cutting plane. Its +Y axis (the arrow) points to the side that would be removed.
    /// Preview: anatomy on that side is clipped away in the shader and the cut is filled with a solid cap (stencil
    /// technique, so the cut face shows liver tissue with tumour and vessel cross-sections). Visual only: volumes and
    /// margins come from the backend. The plane lives under PatientSpace, so it follows the twin and converts to LPS mm.
    /// </summary>
    public class CuttingPlaneTool : MonoBehaviour
    {
        public TwinLoader Loader;
        [Tooltip("CBYC/CutStencil and CBYC/CutCap (assigned in the scene so they are included in builds).")]
        public Shader StencilShader, CapShader;
        public float PlaneSizeMetres = 0.22f;
        [Tooltip("Draw solid caps. Needs closed meshes; turn off on weak hardware to save fill rate.")]
        public bool SolidCaps = true;
        public bool Active { get; private set; }

        public static readonly Color PlaneColor = new(0.04f, 0.36f, 0.67f, 0.18f);
        public static readonly Color ResectedSideColor = new(0.85f, 0.42f, 0.05f, 1f);

        static readonly int ClipPlaneId = Shader.PropertyToID("_CBYC_ClipPlane");
        static readonly int ClipEnabledId = Shader.PropertyToID("_CBYC_ClipEnabled");

        Transform _gizmo;
        Pose _lastPose;
        readonly List<GameObject> _capObjects = new();
        readonly List<(StructureNode node, GameObject root)> _caps = new();
        Mesh _capQuad;

        /// <summary>Raised when the plane moves (results computed before that are stale).</summary>
        public event Action Moved;

        void OnEnable()
        {
            if (Loader != null) Loader.Loaded += OnTwinLoaded;
        }

        void OnDisable()
        {
            if (Loader != null) Loader.Loaded -= OnTwinLoaded;
            Shader.SetGlobalFloat(ClipEnabledId, 0f);
        }

        void OnTwinLoaded(TwinLoader _loader)
        {
            ClearCaps();
            // a gizmo built while the twin was still loading has the wrong centre; rebuild it
            if (_gizmo != null) Overlay.SafeDestroy(_gizmo.gameObject);
            _gizmo = null;
            if (Active) { Active = false; SetActive(true); }
        }

        public void SetActive(bool on)
        {
            if (on == Active) return;
            Active = on;
            if (Loader == null || Loader.PatientSpace == null) { Active = false; return; }
            if (on && Loader.IsLoading) return; // built when loading finishes (OnTwinLoaded)
            if (on)
            {
                if (_gizmo == null) { BuildGizmo(); ResetPlane(); }
                _gizmo.gameObject.SetActive(true);
                if (SolidCaps) BuildCaps();
                foreach (var n in Loader.Structures) n.SetCulling(SolidCaps);
            }
            else
            {
                if (_gizmo != null) _gizmo.gameObject.SetActive(false);
                ClearCaps();
                foreach (var n in Loader.Structures) n.SetCulling(true);
                Shader.SetGlobalFloat(ClipEnabledId, 0f);
            }
        }

        /// <summary>Puts the plane through the liver's centre, removing the patient's right side.</summary>
        public void ResetPlane()
        {
            if (_gizmo == null) return;
            var ps = Loader.PatientSpace;
            var organ = Loader.Structures.Find(n => n != null && n.Type == StructureType.Organ);
            _gizmo.localPosition = organ != null ? organ.LocalBounds(ps).center : -ps.localPosition;
            _gizmo.localRotation = Quaternion.FromToRotation(Vector3.up, PatientCoordinates.LpsDirectionToUnity(new Vector3(-1, 0, 0)));
        }

        /// <summary>The plane in DICOM LPS mm, as sent to the backend.</summary>
        public PlanePayload CurrentPlaneLps()
        {
            var ps = Loader.PatientSpace;
            var p = PatientCoordinates.TwinLocalToLpsMm(ps, _gizmo.position);
            var n = PatientCoordinates.TwinLocalDirectionToLps(ps, _gizmo.up);
            return new PlanePayload { PointLpsMm = new[] { p.x, p.y, p.z }, NormalLps = new[] { n.x, n.y, n.z } };
        }

        /// <summary>Places the plane from LPS values (e.g. a saved plan or the shared workspace).</summary>
        public void SetPlaneLps(PlanePayload plane)
        {
            if (_gizmo == null) return;
            var local = PatientCoordinates.LpsMmToUnity(new Vector3(plane.PointLpsMm[0], plane.PointLpsMm[1], plane.PointLpsMm[2]));
            var dir = PatientCoordinates.LpsDirectionToUnity(new Vector3(plane.NormalLps[0], plane.NormalLps[1], plane.NormalLps[2]));
            _gizmo.localPosition = local;
            _gizmo.localRotation = Quaternion.FromToRotation(Vector3.up, dir);
            _lastPose = new Pose(local, _gizmo.localRotation); // a loaded plan is not a user move
        }

        public Transform Gizmo => _gizmo;

        void LateUpdate()
        {
            if (!Active || _gizmo == null) return;
            var n = _gizmo.up;
            var p = _gizmo.position;
            Shader.SetGlobalVector(ClipPlaneId, new Vector4(n.x, n.y, n.z, -Vector3.Dot(n, p)));
            Shader.SetGlobalFloat(ClipEnabledId, 1f);

            // every cap shares the plane's exact world transform, so their depths are identical (coplanar) and
            // smaller structures can paint over the liver's cap
            if (_caps.Count > 0)
            {
                var rot = Quaternion.LookRotation(n, Mathf.Abs(Vector3.Dot(n, Vector3.up)) > 0.95f ? Vector3.forward : Vector3.up);
                foreach (var (node, root) in _caps)
                {
                    bool show = node != null && node.Visible && node.Opacity > 0.001f;
                    if (root.activeSelf != show) root.SetActive(show);
                    root.transform.SetPositionAndRotation(p, rot);
                }
            }

            var pose = new Pose(_gizmo.localPosition, _gizmo.localRotation);
            if (pose != _lastPose) { _lastPose = pose; Moved?.Invoke(); }
        }

        // ------------------------------------------------------------------ solid caps
        void BuildCaps()
        {
            ClearCaps();
            var sh = StencilShader != null ? StencilShader : Shader.Find("CBYC/CutStencil");
            var cs = CapShader != null ? CapShader : Shader.Find("CBYC/CutCap");
            if (sh == null || cs == null) { Debug.LogWarning("[CuttingPlaneTool] cap shaders missing; solid caps disabled."); return; }
            _capQuad ??= MakeQuad(0.8f);
            // organs first, then segments, vessels, tumours: later caps are drawn over earlier ones
            int rank(StructureNode n) => n.Type switch { StructureType.Organ => 0, StructureType.Segment => 1, StructureType.Vessel => 2, StructureType.Tumor => 3, _ => 4 };
            int i = 0;
            foreach (var node in Loader.Structures.Where(n => n != null).OrderBy(rank))
            {
                int queueBase = 2100 + 2 * i++;
                var stencilMat = new Material(sh) { renderQueue = queueBase };
                foreach (var mf in node.GetComponentsInChildren<MeshFilter>(true))
                {
                    var go = new GameObject("CutStencil");
                    go.transform.SetParent(mf.transform, false);
                    go.AddComponent<MeshFilter>().sharedMesh = mf.sharedMesh;
                    var r = go.AddComponent<MeshRenderer>();
                    r.sharedMaterial = stencilMat;
                    r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                    r.receiveShadows = false;
                    _capObjects.Add(go);
                }
                var capMat = new Material(cs) { renderQueue = queueBase + 1 };
                var tint = node.Type == StructureType.Organ || node.Type == StructureType.Segment
                    ? Color.Lerp(node.BaseColor, Color.white, 0.38f) : Color.Lerp(node.BaseColor, Color.white, 0.1f);
                capMat.SetColor("_BaseColor", tint);
                var capRoot = new GameObject("CutCap_" + node.Id);
                capRoot.transform.SetParent(transform, false);
                capRoot.AddComponent<MeshFilter>().sharedMesh = _capQuad;
                var cr = capRoot.AddComponent<MeshRenderer>();
                cr.sharedMaterial = capMat;
                cr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                cr.receiveShadows = false;
                _caps.Add((node, capRoot));
                _capObjects.Add(capRoot);
            }
        }

        void ClearCaps()
        {
            foreach (var go in _capObjects) if (go != null) Overlay.SafeDestroy(go);
            _capObjects.Clear();
            _caps.Clear();
        }

        /// <summary>A quad facing +Z (so LookRotation(normal) makes it lie on the plane), 0.8 m wide.</summary>
        static Mesh MakeQuad(float size)
        {
            var h = size * 0.5f;
            var m = new Mesh { name = "CutCapQuad" };
            m.vertices = new[] { new Vector3(-h, -h, 0), new Vector3(h, -h, 0), new Vector3(h, h, 0), new Vector3(-h, h, 0) };
            m.triangles = new[] { 0, 2, 1, 0, 3, 2 };
            m.normals = new[] { Vector3.back, Vector3.back, Vector3.back, Vector3.back };
            m.bounds = new Bounds(Vector3.zero, new Vector3(size, size, 0.01f));
            return m;
        }

        // ------------------------------------------------------------------ gizmo
        void BuildGizmo()
        {
            var ps = Loader.PatientSpace;
            _gizmo = new GameObject("CutPlane").transform;
            _gizmo.SetParent(ps, false);

            var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
            quad.name = "Surface";
            Overlay.SafeDestroy(quad.GetComponent<Collider>());
            quad.transform.SetParent(_gizmo, false);
            quad.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
            quad.transform.localScale = Vector3.one * PlaneSizeMetres;
            var r = quad.GetComponent<MeshRenderer>();
            r.sharedMaterial = new Material(Shader.Find("Sprites/Default")) { renderQueue = 3050 };
            var block = new MaterialPropertyBlock();
            block.SetColor("_Color", PlaneColor);
            r.SetPropertyBlock(block);

            // arrow to the resected side
            Overlay.Line(_gizmo, "Arrow", Vector3.zero, Vector3.up * 0.05f, ResectedSideColor, 0.0025f);
            Overlay.Dot(_gizmo, "ArrowTip", Vector3.up * 0.05f, ResectedSideColor, 0.007f);
            Overlay.Label(_gizmo, "ArrowLabel", Vector3.up * 0.062f, "removed side", ResectedSideColor, 0.1f);

            var box = _gizmo.gameObject.AddComponent<BoxCollider>();
            box.size = new Vector3(PlaneSizeMetres, 0.006f, PlaneSizeMetres);
            var rb = _gizmo.gameObject.AddComponent<Rigidbody>();
            rb.isKinematic = true;
            rb.useGravity = false;
            var grab = _gizmo.gameObject.AddComponent<XRGrabInteractable>();
            grab.throwOnDetach = false;
            grab.useDynamicAttach = true;
            grab.retainTransformParent = true;
            var gt = _gizmo.gameObject.AddComponent<XRGeneralGrabTransformer>();
            gt.allowTwoHandedScaling = false;
        }
    }
}
