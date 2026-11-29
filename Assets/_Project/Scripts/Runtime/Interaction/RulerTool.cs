using System;
using CutBeforeYouCut.Twin;
using CutBeforeYouCut.UI;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;

namespace CutBeforeYouCut.Interaction
{
    /// <summary>
    /// Point-to-point ruler on the twin's surfaces. PREVIEW ONLY (ADR 0002): the value is computed in Unity, shown
    /// in a distinct style and never saved or reported. Points are stored in PatientSpace so they follow the twin
    /// when it is moved or scaled, and the distance is computed in patient millimetres (display scale removed).
    /// </summary>
    public class RulerTool : MonoBehaviour
    {
        public TwinLoader Loader;
        [Tooltip("Ray origin, usually the right controller.")]
        public Transform RayOrigin;
        [Tooltip("Button that places a point, usually the right controller's Activate (trigger).")]
        public InputActionReference PlaceAction;
        public LayerMask SurfaceLayers = ~0;
        public float MaxRayMetres = 3f;
        public bool Active;

        public static readonly Color PreviewColor = new(1f, 0.35f, 0.85f, 1f);

        Transform _root;
        Vector3? _a, _b; // PatientSpace local
        TextMeshPro _label;

        public float? LastDistanceMm { get; private set; }
        public event Action<float?> Changed;

        void OnEnable()
        {
            if (PlaceAction != null)
            {
                PlaceAction.action.performed += OnPlace;
                PlaceAction.action.Enable();
            }
        }

        void OnDisable()
        {
            if (PlaceAction != null) PlaceAction.action.performed -= OnPlace;
        }

        public void SetActive(bool active)
        {
            Active = active;
            if (!active) Clear();
        }

        void OnPlace(InputAction.CallbackContext _)
        {
            if (!Active || RayOrigin == null) return;
            if (Physics.Raycast(RayOrigin.position, RayOrigin.forward, out var hit, MaxRayMetres, SurfaceLayers, QueryTriggerInteraction.Ignore)
                && hit.collider.GetComponentInParent<StructureNode>() != null)
                AddPointWorld(hit.point);
        }

        /// <summary>Adds a point given in world space. Third point starts a new measurement.</summary>
        public void AddPointWorld(Vector3 world)
        {
            var ps = Loader != null ? Loader.PatientSpace : null;
            if (ps == null) return;
            var local = ps.InverseTransformPoint(world);
            if (_a == null || _b != null) { Clear(); _a = local; }
            else _b = local;
            Redraw();
        }

        public void Clear()
        {
            _a = _b = null;
            LastDistanceMm = null;
            if (_root != null) Overlay.SafeDestroy(_root.gameObject);
            _root = null;
            Changed?.Invoke(null);
        }

        void Redraw()
        {
            var ps = Loader.PatientSpace;
            if (_root != null) Overlay.SafeDestroy(_root.gameObject);
            _root = new GameObject("RulerPreview").transform;
            _root.SetParent(ps, false);

            Overlay.Dot(_root, "a", _a.Value, PreviewColor, 0.004f);
            if (_b == null) { Changed?.Invoke(null); return; }

            Overlay.Dot(_root, "b", _b.Value, PreviewColor, 0.004f);
            Overlay.Line(_root, "line", _a.Value, _b.Value, PreviewColor, 0.001f);

            LastDistanceMm = MeasurementMath.PreviewDistanceMm(ps, ps.TransformPoint(_a.Value), ps.TransformPoint(_b.Value));
            _label = Overlay.Label(_root, "label", (_a.Value + _b.Value) * 0.5f + Vector3.up * 0.01f,
                $"<i>preview</i> {LastDistanceMm:0.0} mm", PreviewColor, 0.12f);
            Changed?.Invoke(LastDistanceMm);
        }
    }
}
