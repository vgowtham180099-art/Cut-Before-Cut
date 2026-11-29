using CutBeforeYouCut.Data;
using CutBeforeYouCut.UI;
using Newtonsoft.Json;
using NUnit.Framework;

namespace CutBeforeYouCut.Tests
{
    public class ComparisonTests
    {
        const string Json = @"{""tumour_ids"":[""tumor_01""],""labels"":{""tumor_01"":""Tumour 1""},""rows"":[
          {""plan_id"":""a"",""name"":""Right"",""revision"":2,""planes"":1,""resected_volume_ml"":483.8,""remnant_volume_ml"":483.9,""remnant_fraction"":0.5,
           ""tumours"":{""tumor_01"":{""status"":""removed"",""margin_to_cut_mm"":3.1,""fraction_resected"":1.0}},""transected_vessels"":[""portal_vein""],""warnings"":[]},
          {""plan_id"":""b"",""name"":""Left"",""revision"":1,""planes"":2,""resected_volume_ml"":100,""remnant_volume_ml"":867.7,""remnant_fraction"":0.9,
           ""tumours"":{""tumor_01"":{""status"":""split by cut"",""margin_to_cut_mm"":null,""fraction_resected"":0.456}},""transected_vessels"":[],""warnings"":[""x""]}]}";

        [Test]
        public void ParsesBackendComparison()
        {
            var c = JsonConvert.DeserializeObject<CompareResponse>(Json);
            Assert.That(c.Rows.Count, Is.EqualTo(2));
            Assert.That(c.Rows[0].Tumours["tumor_01"].MarginToCutMm, Is.EqualTo(3.1).Within(1e-9));
            Assert.That(c.Rows[1].Tumours["tumor_01"].MarginToCutMm, Is.Null);
        }

        [Test]
        public void FormatsEveryPlanAndTumourWithoutRoundingSplitsUp()
        {
            var text = PlansPanel.FormatComparison(JsonConvert.DeserializeObject<CompareResponse>(Json));
            StringAssert.Contains("Right", text);
            StringAssert.Contains("Left", text);
            StringAssert.Contains("removed 3.1mm", text);
            StringAssert.Contains("split 45%", text);   // 45.6% floors to 45, never rounds up to look more complete
            StringAssert.Contains("2 planes", text);
        }

        [Test]
        public void EmptyComparisonFormatsToNothing()
        {
            Assert.That(PlansPanel.FormatComparison(new CompareResponse()), Is.EqualTo(""));
        }
    }
}
