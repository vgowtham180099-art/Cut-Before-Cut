using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using NUnit.Framework;
using UnityEngine;

namespace CutBeforeYouCut.Tests
{
    public class ResectionTests
    {
        [Test]
        public void PlanePoseConvertsToLpsIgnoringDisplayScaleAndPlacement()
        {
            var root = new GameObject("TwinRoot").transform;
            try
            {
                root.SetPositionAndRotation(new Vector3(0.1f, 1.2f, 0.5f), Quaternion.Euler(0, 50, 20));
                root.localScale = Vector3.one * 1.4f;
                var ps = new GameObject("PatientSpace").transform;
                ps.SetParent(root, false);
                ps.localPosition = new Vector3(0.04f, 0.01f, -0.02f);
                var gizmo = new GameObject("CutPlane").transform;
                gizmo.SetParent(ps, false);

                var lpsPoint = new Vector3(-40f, 5f, 12f);
                var lpsNormal = new Vector3(-1f, 0f, 0f);
                gizmo.localPosition = PatientCoordinates.LpsMmToUnity(lpsPoint);
                gizmo.localRotation = Quaternion.FromToRotation(Vector3.up, PatientCoordinates.LpsDirectionToUnity(lpsNormal));

                var p = PatientCoordinates.TwinLocalToLpsMm(ps, gizmo.position);
                var n = PatientCoordinates.TwinLocalDirectionToLps(ps, gizmo.up);
                Assert.That(Vector3.Distance(p, lpsPoint), Is.LessThan(0.01f));
                Assert.That(Vector3.Distance(n, lpsNormal), Is.LessThan(1e-4f));
            }
            finally { Object.DestroyImmediate(root.gameObject); }
        }

        [Test]
        public void RequestJsonUsesContractFieldNames()
        {
            var req = new SavePlanRequest
            {
                Name = "Plan 1",
                Planes = { new PlanePayload { PointLpsMm = new[] { 1f, 2f, 3f }, NormalLps = new[] { 0f, 0f, 1f } } }
            };
            var j = JObject.Parse(JsonConvert.SerializeObject(req));
            Assert.That(j["name"]!.Value<string>(), Is.EqualTo("Plan 1"));
            Assert.That(j["target_structure"]!.Value<string>(), Is.EqualTo("liver"));
            Assert.That(j["planes"]![0]!["point_lps_mm"]![2]!.Value<float>(), Is.EqualTo(3f));
            Assert.That(j["planes"]![0]!["normal_lps"], Is.Not.Null);
            Assert.That(j.ContainsKey("plan_id"), Is.False, "null plan_id must be omitted so the backend assigns one");
        }

        [Test]
        public void ResultJsonParses()
        {
            var r = JsonConvert.DeserializeObject<EvaluateResponse>(@"{""results"":{""resected_volume_ml"":483.8,""remnant_volume_ml"":483.9,
                ""total_volume_ml"":967.7,""remnant_fraction"":0.5,""target_structure"":""liver"",
                ""tumours"":[{""structure"":""tumor_01"",""status"":""removed"",""fraction_resected"":1.0,""margin_to_cut_mm"":3.1}],
                ""transected_vessels"":[{""structure"":""hepatic_veins"",""cut_surface_voxels"":12}],
                ""method"":""m"",""method_version"":""2"",""computed_at"":""x"",""warnings"":[]},""compute_ms"":120.5}");
            Assert.That(r.Results.RemnantFraction, Is.EqualTo(0.5).Within(1e-9));
            Assert.That(r.Results.Tumours[0].MarginToCutMm, Is.EqualTo(3.1).Within(1e-9));
            Assert.That(r.Results.TransectedVessels[0].Structure, Is.EqualTo("hepatic_veins"));
        }
    }
}
