using System;
using System.Collections.Generic;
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
    /// Preview: anatomy on that side is clipped away in the shader (visual only). Numbers come from the backend.
    /// The plane lives under PatientSpace, so it follows the twin and converts cleanly to LPS mm.
    /// </summary>
    public class CuttingPlaneTool : MonoBehaviour
    {
        public TwinLoader Loader;
        [Tooltip("CBYC/ClippedAnatomy (assigned in the scene so it is included in builds).")]
        public Shader ClipShader;
        public float PlaneSizeMetres = 0.22f;
        public bool Active { get; private set; }

        public static readonly Color PlaneColor = new(0.3f, 0.9f, 1f, 0.22f);
        public static readonly Color ResectedSideColor = new(1f, 0.55f, 0.15f, 1f);

        static readonly int ClipPlaneId = Shader.PropertyToID("_CBYC_ClipPlane");
        static readonly int ClipEnabledId = Shader.PropertyToID("_CBYC_ClipEnabled");

        Transform _gizmo;
        readonly Dictionary<Renderer, Material[]> _original = new();
        Pose _lastPose;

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

        void OnTwinLoaded(TwinLoader _)
        {
            _original.Clear();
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
                SwapMaterials(true);
            }
            else
            {
                if (_gizmo != null) _gizmo.gameObject.SetActive(false);
                SwapMaterials(false);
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

        /// <summary>Places the plane from LPS values (e.g. a saved plan).</summary>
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

            var pose = new Pose(_gizmo.localPosition, _gizmo.localRotation);
            if (pose != _lastPose) { _lastPose = pose; Moved?.Invoke(); }
        }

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

        void SwapMaterials(bool clipped)
        {
            if (Loader == null) return;
            foreach (var node in Loader.Structures)
            {
                if (node == null) continue;
                foreach (var r in node.GetComponentsInChildren<Renderer>(true))
                {
                    if (clipped)
                    {
                        if (!_original.ContainsKey(r)) _original[r] = r.sharedMaterials;
                        var m = new Material(ClipShader != null ? ClipShader : Shader.Find("CBYC/ClippedAnatomy"));
                        m.SetColor("_BaseColor", node.BaseColor);
                        bool transparent = node.BaseColor.a < 0.999f;
                        m.SetFloat("_SrcBlend", transparent ? 5f : 1f);   // SrcAlpha : One
                        m.SetFloat("_DstBlend", transparent ? 10f : 0f);  // OneMinusSrcAlpha : Zero
                        m.SetFloat("_ZWrite", transparent ? 0f : 1f);
                        m.renderQueue = transparent ? 3000 : 2000;
                        var mats = new Material[r.sharedMaterials.Length];
                        for (int i = 0; i < mats.Length; i++) mats[i] = m;
                        r.sharedMaterials = mats;
                    }
                    else if (_original.TryGetValue(r, out var orig))
                    {
                        r.sharedMaterials = orig;
                    }
                }
            }
            if (!clipped) _original.Clear();
        }
    }
}
