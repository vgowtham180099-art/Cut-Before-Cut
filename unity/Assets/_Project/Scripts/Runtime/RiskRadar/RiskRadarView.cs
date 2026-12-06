using System.Collections.Generic;
using System.Linq;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using CutBeforeYouCut.UI;
using UnityEngine;

namespace CutBeforeYouCut.RiskRadar
{
    /// <summary>
    /// Draws the backend's closest-point pairs (tumour to vessel, tumour to liver capsule) in 3D.
    /// Display only: every value comes from measurements.json (ADR 0002). The distance filter is a viewing
    /// convenience, not a clinical threshold, and the view makes no risk judgement.
    /// </summary>
    [RequireComponent(typeof(TwinLoader))]
    public class RiskRadarView : MonoBehaviour
    {
        [Tooltip("Show pairs at or below this distance (mm). Display filter only.")]
        public float ShowWithinMm = 10f;
        public bool Visible = true;
        public Color GapColor = new(0.3f, 0.9f, 1f, 1f);
        public Color ContactColor = new(1f, 0.55f, 0.15f, 1f);

        TwinLoader _loader;
        Transform _root;
        public readonly List<Measurement> Shown = new();

        TwinLoader Loader => _loader != null ? _loader : (_loader = GetComponent<TwinLoader>());
        void OnEnable() => Loader.Loaded += OnLoaded;
        void OnDisable() => Loader.Loaded -= OnLoaded;

        void OnLoaded(TwinLoader _) => Rebuild();

        public void SetVisible(bool v)
        {
            Visible = v;
            if (_root != null) _root.gameObject.SetActive(v);
        }

        public void Rebuild()
        {
            if (_root != null) Overlay.SafeDestroy(_root.gameObject);
            Shown.Clear();
            if (Loader.PatientSpace == null || Loader.Measurements == null) return;

            _root = new GameObject("RiskRadar").transform;
            _root.SetParent(Loader.PatientSpace, false); // built active so TextMeshPro initialises; hidden below

            foreach (var m in Pairs(Loader.Measurements, ShowWithinMm))
            {
                var a = MeasurementMath.LpsToPatientLocal(m.ClosestPointsLpsMm[0]);
                var b = MeasurementMath.LpsToPatientLocal(m.ClosestPointsLpsMm[1]);
                bool contact = m.Value <= 0.0 || (m.Warnings?.Count ?? 0) > 0;
                var color = contact ? ContactColor : GapColor;
                var group = new GameObject(m.Id).transform;
                group.SetParent(_root, false);
                if (contact)
                {
                    // contact: a single marker at the touching point; the panel lists the details
                    Overlay.Dot(group, "contact", a, color, 0.005f);
                }
                else
                {
                    Overlay.Line(group, "line", a, b, color, 0.0012f);
                    Overlay.Dot(group, "a", a, color, 0.003f);
                    Overlay.Dot(group, "b", b, color, 0.003f);
                    Overlay.Label(group, "label", (a + b) * 0.5f + Vector3.up * 0.008f, $"{m.Value:0.0} mm", color, 0.12f);
                }
                Shown.Add(m);
            }
            _root.gameObject.SetActive(Visible);
        }

        /// <summary>Distance measurements with closest points, at or below the filter, nearest first.</summary>
        public static IEnumerable<Measurement> Pairs(MeasurementsDoc doc, float withinMm) =>
            doc.Measurements
               .Where(m => (m.Kind == "min_distance" || m.Kind == "surface_margin")
                           && m.ClosestPointsLpsMm is { Count: 2 } && m.Value <= withinMm)
               .OrderBy(m => m.Value);
    }
}
