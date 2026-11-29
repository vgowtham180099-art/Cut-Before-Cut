using UnityEngine;

namespace CutBeforeYouCut.Twin
{
    /// <summary>
    /// The single place where DICOM patient space (LPS, millimetres) maps to Unity world space (metres).
    /// See docs/adr/0001-coordinate-frames.md in the companion workspace.
    ///   unity.x = L * 0.001   (patient's left appears on the viewer's right)
    ///   unity.y = S * 0.001   (head up)
    ///   unity.z = P * 0.001   (patient's back faces away from the viewer)
    /// Display scale is applied on a parent transform and must never be used for numbers shown to users.
    /// </summary>
    public static class PatientCoordinates
    {
        public const double MillimetresToMetres = 0.001;

        public static Vector3 LpsMmToUnity(Vector3 lpsMm) =>
            new Vector3(lpsMm.x, lpsMm.z, lpsMm.y) * (float)MillimetresToMetres;

        public static Vector3 LpsMmToUnity(double l, double p, double s) =>
            new Vector3((float)(l * MillimetresToMetres), (float)(s * MillimetresToMetres), (float)(p * MillimetresToMetres));

        public static Vector3 UnityToLpsMm(Vector3 unityM)
        {
            var mm = unityM / (float)MillimetresToMetres;
            return new Vector3(mm.x, mm.z, mm.y);
        }

        /// <summary>Directions (plane normals) map with the same axis swap but no scaling.</summary>
        public static Vector3 LpsDirectionToUnity(Vector3 lps) => new Vector3(lps.x, lps.z, lps.y).normalized;

        public static Vector3 UnityDirectionToLps(Vector3 unity) => new Vector3(unity.x, unity.z, unity.y).normalized;

        /// <summary>
        /// Converts a point from the twin's local space (the space GLBs are loaded into) to LPS mm.
        /// Use this for anything leaving Unity (plans, picked points) so the display scale and placement are removed.
        /// </summary>
        public static Vector3 TwinLocalToLpsMm(Transform twinRoot, Vector3 worldPoint) =>
            UnityToLpsMm(twinRoot.InverseTransformPoint(worldPoint));

        public static Vector3 TwinLocalDirectionToLps(Transform twinRoot, Vector3 worldDirection) =>
            UnityDirectionToLps(twinRoot.InverseTransformDirection(worldDirection));
    }
}
