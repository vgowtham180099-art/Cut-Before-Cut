using CutBeforeYouCut.Data;
using CutBeforeYouCut.Twin;
using NUnit.Framework;
using UnityEngine;

namespace CutBeforeYouCut.Tests
{
    public class BridgeSelectionTests
    {
        static StructureNode Node(Transform parent, string id, StructureType type)
        {
            var go = new GameObject(id);
            go.transform.SetParent(parent, false);
            go.AddComponent<MeshFilter>();
            go.AddComponent<MeshRenderer>();
            var n = go.AddComponent<StructureNode>();
            n.Id = id; n.Label = id; n.Type = type;
            return n;
        }

        [Test]
        public void SelectHighlightsOneStructureAndIgnoresUnknownIds()
        {
            var root = new GameObject("loader");
            var loader = root.AddComponent<TwinLoader>();
            var a = Node(root.transform, "liver", StructureType.Organ);
            var b = Node(root.transform, "tumor_01", StructureType.Tumor);
            loader.Structures.Add(a); loader.Structures.Add(b);
            string raised = "none";
            loader.SelectionChanged += id => raised = id ?? "cleared";

            loader.Select("tumor_01");
            Assert.AreEqual("tumor_01", loader.SelectedId);
            Assert.AreEqual("tumor_01", raised);

            loader.Select("does_not_exist");   // unknown id clears the selection
            Assert.IsNull(loader.SelectedId);
            Assert.AreEqual("cleared", raised);
            Object.DestroyImmediate(root);
        }

        [Test]
        public void OpacityIsClampedAndSwitchesToTransparentBelowOne()
        {
            var root = new GameObject("n");
            var n = Node(root.transform, "liver", StructureType.Organ);
            var shader = Shader.Find("CBYC/Anatomy");
            Assert.NotNull(shader);
            n.InitMaterial(shader, 1f);
            Assert.AreEqual(2000, n.Material.renderQueue);
            n.Opacity = 1.7f;
            Assert.AreEqual(1f, n.Opacity);
            n.Opacity = 0.3f;
            Assert.AreEqual(3000, n.Material.renderQueue);
            Assert.AreEqual(0f, n.Material.GetFloat("_ZWrite"));
            Object.DestroyImmediate(root);
        }
    }
}
