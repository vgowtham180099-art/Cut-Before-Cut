using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using NUnit.Framework;
using UnityEngine;

namespace CutBeforeYouCut.Tests
{
    /// <summary>
    /// Same landmark table as contracts/examples/coordinate_landmarks.json in the companion workspace
    /// (also used by pipeline/tests/test_coordinates.py). Keep them in sync.
    /// </summary>
    public class PatientCoordinatesTests
    {
        const float Tol = 1e-6f;

        static readonly (string name, Vector3 lpsMm, Vector3 unityM)[] Landmarks =
        {
            ("origin",            new Vector3(0, 0, 0),           new Vector3(0, 0, 0)),
            ("patient_left",      new Vector3(100, 0, 0),         new Vector3(0.1f, 0, 0)),
            ("patient_posterior", new Vector3(0, 100, 0),         new Vector3(0, 0, 0.1f)),
            ("patient_superior",  new Vector3(0, 0, 100),         new Vector3(0, 0.1f, 0)),
            ("mixed",             new Vector3(-25.5f, 40, 1200),  new Vector3(-0.0255f, 1.2f, 0.04f)),
        };

        [Test]
        public void LandmarksMapToUnity()
        {
            foreach (var (name, lps, unity) in Landmarks)
            {
                var got = PatientCoordinates.LpsMmToUnity(lps);
                Assert.That(Vector3.Distance(got, unity), Is.LessThan(Tol), $"{name}: got {got:F6}, expected {unity:F6}");
            }
        }

        [Test]
        public void RoundTripIsIdentity()
        {
            var rng = new System.Random(0);
            for (int i = 0; i < 100; i++)
            {
                var p = new Vector3((float)(rng.NextDouble() * 1000 - 500), (float)(rng.NextDouble() * 1000 - 500), (float)(rng.NextDouble() * 1000 - 500));
                var back = PatientCoordinates.UnityToLpsMm(PatientCoordinates.LpsMmToUnity(p));
                Assert.That(Vector3.Distance(back, p), Is.LessThan(1e-3f));
            }
        }

        [Test]
        public void PatientLeftIsViewerRight_HeadIsUp_BackIsAway()
        {
            // Viewer stands at -Z looking along +Z at a patient who faces them.
            Assert.That(PatientCoordinates.LpsDirectionToUnity(new Vector3(1, 0, 0)), Is.EqualTo(Vector3.right));
            Assert.That(PatientCoordinates.LpsDirectionToUnity(new Vector3(0, 0, 1)), Is.EqualTo(Vector3.up));
            Assert.That(PatientCoordinates.LpsDirectionToUnity(new Vector3(0, 1, 0)), Is.EqualTo(Vector3.forward));
        }

        [Test]
        public void TwinLocalConversionIgnoresDisplayScaleAndPlacement()
        {
            var root = new GameObject("TwinRoot").transform;
            try
            {
                root.SetPositionAndRotation(new Vector3(1, 0.8f, 0.5f), Quaternion.Euler(0, 37, 0));
                root.localScale = Vector3.one * 3f; // enlarged display
                var lps = new Vector3(12, -34, 56);
                var world = root.TransformPoint(PatientCoordinates.LpsMmToUnity(lps));
                var back = PatientCoordinates.TwinLocalToLpsMm(root, world);
                Assert.That(Vector3.Distance(back, lps), Is.LessThan(1e-2f));
            }
            finally { Object.DestroyImmediate(root.gameObject); }
        }
    }

    public class TwinManifestTests
    {
        const string Valid = @"{
          ""schema_version"": ""0.1"", ""case_id"": ""ircadb_01"", ""twin_version"": 1,
          ""created_at"": ""2026-11-29T10:00:00Z"",
          ""coordinate_frame"": { ""authoritative"": ""DICOM_LPS"", ""units"": ""mm"", ""mesh_export"": ""GLTF_RSP_METRES"" },
          ""source"": { ""modality"": ""CT"", ""dataset"": ""3D-IRCADb-01"" },
          ""pipeline"": { ""version"": ""0.1.0"" },
          ""structures"": [ { ""id"": ""liver"", ""type"": ""organ"", ""label"": ""Liver"", ""mesh"": ""structures/liver.glb"", ""review_status"": ""reviewed"" } ]
        }";

        [Test]
        public void ParsesValidManifest()
        {
            var m = TwinManifest.Parse(Valid);
            Assert.That(m.CaseId, Is.EqualTo("ircadb_01"));
            Assert.That(m.Structures[0].Type, Is.EqualTo(StructureType.Organ));
            Assert.That(m.Structures[0].ReviewStatus, Is.EqualTo(ReviewStatus.Reviewed));
        }

        [Test]
        public void RejectsWrongCoordinateFrame()
        {
            var bad = Valid.Replace("GLTF_RSP_METRES", "SOMETHING_ELSE");
            Assert.Throws<System.FormatException>(() => TwinManifest.Parse(bad));
        }
    }
}
