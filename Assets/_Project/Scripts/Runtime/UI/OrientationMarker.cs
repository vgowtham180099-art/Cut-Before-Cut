using CutBeforeYouCut.Twin;
using TMPro;
using UnityEngine;

namespace CutBeforeYouCut.UI
{
    /// <summary>
    /// Always-visible patient orientation letters around the twin (R/L, A/P, S/I), placed using ADR 0001 so a
    /// mirrored display would be obvious. Letters billboard toward the viewer.
    /// </summary>
    [RequireComponent(typeof(TwinLoader))]
    public class OrientationMarker : MonoBehaviour
    {
        public float Margin = 0.03f;
        public float FontSize = 0.35f;
        readonly System.Collections.Generic.List<Transform> _labels = new();

        void OnEnable() => GetComponent<TwinLoader>().Loaded += Build;
        void OnDisable() => GetComponent<TwinLoader>().Loaded -= Build;

        void Build(TwinLoader loader)
        {
            foreach (var l in _labels) if (l) Destroy(l.gameObject);
            _labels.Clear();
            if (loader.Structures.Count == 0) return;
            var e = loader.TwinBounds.extents + Vector3.one * Margin;
            // LPS unit directions mapped to Unity (TwinRoot local space)
            Add("L", PatientCoordinates.LpsDirectionToUnity(new Vector3(1, 0, 0)), e);
            Add("R", PatientCoordinates.LpsDirectionToUnity(new Vector3(-1, 0, 0)), e);
            Add("P", PatientCoordinates.LpsDirectionToUnity(new Vector3(0, 1, 0)), e);
            Add("A", PatientCoordinates.LpsDirectionToUnity(new Vector3(0, -1, 0)), e);
            Add("S", PatientCoordinates.LpsDirectionToUnity(new Vector3(0, 0, 1)), e);
            Add("I", PatientCoordinates.LpsDirectionToUnity(new Vector3(0, 0, -1)), e);
        }

        void Add(string letter, Vector3 dir, Vector3 extents)
        {
            var go = new GameObject("Orientation_" + letter);
            go.transform.SetParent(transform, false);
            go.transform.localPosition = Vector3.Scale(dir, extents);
            var t = go.AddComponent<TextMeshPro>();
            t.text = letter;
            t.fontSize = FontSize;
            t.alignment = TextAlignmentOptions.Center;
            t.color = new Color(1f, 1f, 1f, 0.9f);
            t.outlineWidth = 0.2f;
            t.outlineColor = Color.black;
            t.rectTransform.sizeDelta = new Vector2(0.06f, 0.06f);
            go.AddComponent<Billboard>();
            _labels.Add(go.transform);
        }
    }
}
