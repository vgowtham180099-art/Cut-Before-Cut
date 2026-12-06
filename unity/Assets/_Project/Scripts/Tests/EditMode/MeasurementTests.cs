using System.Linq;
using CutBeforeYouCut.Data;
using CutBeforeYouCut.RiskRadar;
using CutBeforeYouCut.Twin;
using NUnit.Framework;
using UnityEngine;

namespace CutBeforeYouCut.Tests
{
    public class MeasurementTests
    {
        [Test]
        public void PreviewDistanceIsInPatientMillimetresRegardlessOfDisplayScale()
        {
            var root = new GameObject("TwinRoot").transform;
            try
            {
                root.SetPositionAndRotation(new Vector3(0.2f, 1.1f, 0.5f), Quaternion.Euler(10, 70, -5));
                root.localScale = Vector3.one * 2.5f;
                var ps = new GameObject("PatientSpace").transform;
                ps.SetParent(root, false);
                ps.localPosition = new Vector3(0.03f, -0.02f, 0.01f);

                var p1 = new Vector3(-55f, -10f, 10f);
                var p2 = new Vector3(-30f, -10f, 10f); // 25 mm apart in LPS
                var w1 = ps.TransformPoint(PatientCoordinates.LpsMmToUnity(p1));
                var w2 = ps.TransformPoint(PatientCoordinates.LpsMmToUnity(p2));

                Assert.That(Vector3.Distance(w1, w2), Is.EqualTo(0.025f * 2.5f).Within(1e-4f), "world distance includes display scale");
                Assert.That(MeasurementMath.PreviewDistanceMm(ps, w1, w2), Is.EqualTo(25f).Within(0.01f), "reported mm must not");
            }
            finally { Object.DestroyImmediate(root.gameObject); }
        }

        [Test]
        public void BackendPointsMapThroughAdr0001()
        {
            var local = MeasurementMath.LpsToPatientLocal(new[] { 100f, 20f, -50f });
            Assert.That(Vector3.Distance(local, new Vector3(0.1f, -0.05f, 0.02f)), Is.LessThan(1e-6f));
        }

        [Test]
        public void RiskRadarFiltersAndSortsDistancePairs()
        {
            var doc = MeasurementsDoc.Parse(@"{""schema_version"":""0.1"",""case_id"":""x"",""twin_version"":1,""measurements"":[
              {""id"":""v"",""kind"":""volume"",""structures"":[""liver""],""value"":1000,""unit"":""mL"",""method"":""m"",""method_version"":""1""},
              {""id"":""far"",""kind"":""min_distance"",""structures"":[""tumor_01"",""portal_vein""],""value"":12.5,""unit"":""mm"",""method"":""m"",""method_version"":""1"",""closest_points_lps_mm"":[[0,0,0],[12.5,0,0]]},
              {""id"":""near"",""kind"":""min_distance"",""structures"":[""tumor_01"",""hepatic_veins""],""value"":3.0,""unit"":""mm"",""method"":""m"",""method_version"":""1"",""closest_points_lps_mm"":[[0,0,0],[3,0,0]]},
              {""id"":""touch"",""kind"":""surface_margin"",""structures"":[""tumor_01"",""liver""],""value"":0.0,""unit"":""mm"",""method"":""m"",""method_version"":""1"",""closest_points_lps_mm"":[[0,0,0],[0,0,0]],""warnings"":[""contact""]},
              {""id"":""nopts"",""kind"":""min_distance"",""structures"":[""a"",""b""],""value"":1.0,""unit"":""mm"",""method"":""m"",""method_version"":""1""}
            ]}");
            var ids = RiskRadarView.Pairs(doc, 10f).Select(m => m.Id).ToArray();
            Assert.That(ids, Is.EqualTo(new[] { "touch", "near" }));
        }
    }
}
