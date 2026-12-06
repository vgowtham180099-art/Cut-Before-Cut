# MVP status after M5 (2026-11-29)

Measured against the concept document's "MVP must-have" list (section 12). Research prototype, not for clinical use.
Everything below was tested on the synthetic phantom and 3D-IRCADb-01 patients 1, 2 and 4, in the Unity editor with
the XR Interaction Simulator. Nothing has run on a Quest 3 yet.

| Must-have | Status | Where / notes |
|---|---|---|
| DICOM CT import | **Partial** | Pipeline reads DICOM series and NIfTI (`cbyc_pipeline.cli`), validates orientation, spacing, slice gaps. There is no upload in the app yet: twins are built from the command line. |
| Physical coordinate preservation | **Done** | LPS mm end to end (ADR 0001); tested with flipped and oblique scans; GLBs land within 0.02 mm in Unity. |
| Liver, tumour and selected vessel segmentation | **Partial** | Uses expert reference labels from the dataset. No AI segmentation model is wired in yet (TotalSegmentator/MONAI planned). |
| Manual correction | **Partial (outside the app)** | Corrected masks from 3D Slicer drop into the labels folder and rebuild as a new twin version. No in-app correction. |
| 3D reconstruction | **Done** | Watertight meshes per structure, decimated, in the twin package. |
| Geometric measurements | **Done** | Volumes, tumour-vessel and tumour-capsule distances; independently cross-checked (63/63, `docs/validation`). |
| Virtual resection planes | **Done** | Grabbable plane in XR, clip preview; backend computes resected/remnant volume, tumour status and margin, vessels crossed (1 to 3 planes via API). |
| Multiple hypothetical plans | **Done** | Saved as immutable revisions per plan. |
| Comparison | **Done** | `/compare` and the Plans panel: latest revisions side by side, per-tumour status. |
| Report export | **Done** | `report.json` and `report.pdf`: source, review status, measurements, plan comparison, audit trail, limitations. Copies kept under `sample_cases\reports` and logged. |
| Case versioning and audit history | **Done (no accounts)** | Twin versions are immutable folders with a parent link; plan revisions are never overwritten; hash-chained audit log detects tampering. The user name is self-declared (`X-CBYC-User`) until authentication exists. |

## Gaps to close next (outside the M0 to M5 scope)
1. Scan upload and case creation in the app (the import flow discussed on 2026-11-29).
2. AI-assisted segmentation, with an "AI, unreviewed" state and an in-app review step.
3. Authentication and roles, so the audit log records verified users.
4. Device testing on Quest 3: build, frame rate, mesh budgets (some vessel meshes exceed 150k triangles), HTTPS or cleartext policy for the backend.
5. ~~Solid caps on the cut face~~ done (stencil caps in Unity, per-structure caps in the portal).

## Added after the LiverPlanner review (2026-12-06)
- Web portal (light theme) with 3D viewer, QC report, case review, plan comparison, audit, reports and scan import.
- Shared workspace bridge: portal and Unity follow the same case, cut plane, layers, opacity and selection.
- Smoother meshes (Gaussian pre-smoothing, Taubin, normals, LOD1 for headset); Unity shader with smooth lighting.
- Couinaud segments (TotalSegmentator `liver_segments`) with per-segment resection volumes (patient 4 v4).
- Unity panels use the same light theme as the portal.
