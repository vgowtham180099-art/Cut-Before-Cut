# ADR 0001: Coordinate frames and units

Status: Accepted (2026-11-29)

## Context
A left/right mix-up in anatomy is the most dangerous silent bug this project can have. DICOM, glTF and Unity all use different conventions.

| Space | Handedness | Axes | Units |
|---|---|---|---|
| DICOM patient (LPS) | right | +X = patient Left, +Y = Posterior, +Z = Superior | mm |
| glTF 2.0 | right | +Y up, +Z "front" | m |
| Unity world | left | +X right, +Y up, +Z forward (away from viewer) | m |

## Decision
1. **Authoritative space is DICOM LPS in millimetres.** All measurements, cutting planes and stored plan data are in LPS mm.
2. **Unity display mapping** (patient standing, facing the viewer, whose default view looks along +Z):

   ```
   unity.x = +L * 0.001     (patient's left appears on the viewer's right)
   unity.y = +S * 0.001     (head up)
   unity.z = +P * 0.001     (patient's back is away from the viewer)
   ```
   This is a proper rotation of physical space (no mirroring); the y/z swap is exactly what turns right-handed numbers into Unity's left-handed numbers.
3. **GLB export**: glTFast converts glTF to Unity by negating X. The pipeline therefore writes glTF vertices as `(-L, S, P) * 0.001` (i.e. Right, Superior, Posterior in metres), which is right-handed, so triangle winding and normals are kept as computed in LPS.
4. **Display scale** (enlarging the twin) is applied on a parent transform only and is never used when computing or showing numbers.
5. The conversion lives in exactly one place per language:
   - Python: `pipeline/cbyc_pipeline/coordinates.py`
   - C#: `Assets/_Project/Scripts/Runtime/Twin/PatientCoordinates.cs`
   Both are covered by tests using the same landmark table (`contracts/examples/coordinate_landmarks.json`).
6. The Unity viewer always shows an orientation marker (R/L, A/P, S/I).

## Consequences
Any new consumer (web app, report renderer) must use the same mapping or work in LPS directly. Changing it requires a new ADR and updated tests.
