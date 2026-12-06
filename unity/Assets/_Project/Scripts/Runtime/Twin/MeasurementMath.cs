using UnityEngine;

namespace CutBeforeYouCut.Twin
{
    /// <summary>Pure helpers shared by the Risk Radar view and the ruler. All numbers shown to users are in LPS mm.</summary>
    public static class MeasurementMath
    {
        /// <summary>Backend LPS point (mm) to PatientSpace local position (metres).</summary>
        public static Vector3 LpsToPatientLocal(float[] lpsMm) =>
            PatientCoordinates.LpsMmToUnity(new Vector3(lpsMm[0], lpsMm[1], lpsMm[2]));

        /// <summary>
        /// Distance in patient millimetres between two world points, independent of display scale and placement.
        /// </summary>
        public static float PreviewDistanceMm(Transform patientSpace, Vector3 worldA, Vector3 worldB) =>
            Vector3.Distance(PatientCoordinates.TwinLocalToLpsMm(patientSpace, worldA),
                             PatientCoordinates.TwinLocalToLpsMm(patientSpace, worldB));
    }
}
