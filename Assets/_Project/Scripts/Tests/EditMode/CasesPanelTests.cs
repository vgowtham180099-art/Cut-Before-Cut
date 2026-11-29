using System.Collections.Generic;
using CutBeforeYouCut.UI;
using Newtonsoft.Json;
using NUnit.Framework;

namespace CutBeforeYouCut.Tests
{
    public class CasesPanelTests
    {
        [Test]
        public void ParsesCaseSummary()
        {
            var list = JsonConvert.DeserializeObject<List<CasesPanel.CaseSummary>>(@"[{""case_id"":""ircadb_04_upload"",""twin_version"":1,
              ""created_at"":""x"",""dataset"":""3D-IRCADb-01"",""structures"":5,""tumours"":1,""review_status"":[""reviewed""],
              ""has_masks"":true,""plans"":0,""warnings"":0}]");
            Assert.That(list[0].CaseId, Is.EqualTo("ircadb_04_upload"));
            Assert.That(list[0].HasMasks, Is.True);
        }

        [Test]
        public void LabelFlagsUnreviewedAndViewOnlyCases()
        {
            var reviewed = new CasesPanel.CaseSummary { CaseId = "a", TwinVersion = 2, Structures = 5, Tumours = 1, ReviewStatus = { "reviewed" }, HasMasks = true };
            var pending = new CasesPanel.CaseSummary { CaseId = "b", TwinVersion = 1, Structures = 4, Tumours = 2, ReviewStatus = { "in_review" }, HasMasks = false, Plans = 3 };
            var l1 = CasesPanel.Label(reviewed, true);
            var l2 = CasesPanel.Label(pending, false);
            StringAssert.StartsWith("> a  v2", l1);
            StringAssert.DoesNotContain("review pending", l1);
            StringAssert.Contains("review pending", l2);
            StringAssert.Contains("view only", l2);
            StringAssert.Contains("3 plans", l2);
            StringAssert.Contains("2 tumours", l2);
        }
    }
}
