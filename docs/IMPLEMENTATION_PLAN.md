# Cut Before You Cut XR: Implementation Plan

_Draft v0.1, 2026-11-29. Source: `Cut_Before_You_Cut_Product_Concept.pdf` (9 pages)._

> This is a research prototype plan. Nothing built from it may be presented as clinically validated or used to direct patient care (concept doc, section 13).

---

## 0. Where things stand today

| Item | State |
|---|---|
| Unity project | `D:\Unity\Projects\Cut_Before_You_Cut_XR`, **Unity 6.3 (6000.3.12f1)**, URP 17.3 template, Input System 1.19, single `SampleScene`. **No XR packages installed yet.** `com.unity.ai.assistant`, `com.unity.ai.inference` and Visual Scripting are also present. |
| Companion workspace | `D:\Cut_Before_You_Cut_XR`, empty apart from this plan. |
| Version control | Neither folder is a git repo yet. |
| Concept doc's own priorities | Web app (React) is the primary planning workspace; **Unity/OpenXR is an optional immersive client (Stage 3)**. Backend services are the single source of truth for segmentation, geometry and measurements. |

### The key tension to resolve
The concept doc puts Unity last, but the build target you've set up is a Unity XR project. This plan reconciles the two like this:

- **Unity XR is the client we build first**, because that is what you set up and it's the most demonstrable piece.
- It is built **from day one against the doc's architecture**: Unity only visualises and interacts; a small Python service produces the twin and computes authoritative numbers. That way the React web app can be added later without rework, and Unity never becomes "the source of clinical measurements".
- A thin **desktop (non-XR) mode inside the same Unity app** acts as the "desktop workspace" until a web app exists.

If you'd rather follow the doc literally (web-first, Unity later), sections 4 to 6 still apply; only the order of milestones changes. See Open Question Q2.

---

## 1. Recommended XR stack (Unity side)

| Concern | Choice | Why |
|---|---|---|
| Engine | Unity 6.3 (keep 6000.3.12f1; pin it) | Already installed; LTS-track; current XR packages target Unity 6. |
| Render pipeline | URP (already set up) | Required for good standalone-headset performance; supports custom clip/cap shaders. Use the `Mobile_RPAsset` for standalone builds, `PC_RPAsset` for PC VR. |
| XR runtime layer | **OpenXR** via XR Plug-in Management | Named in the concept doc; vendor-neutral. |
| Interaction | **XR Interaction Toolkit 3.x** (+ Starter Assets) | Grab/rotate/scale anatomy, ray UI, near/far interactors, works with controllers and hands. |
| Hands | **XR Hands** | Hand tracking for pinch-to-place cutting planes. |
| Headset vendor layer | Depends on Q1. For Meta Quest: **Unity OpenXR: Meta** (passthrough, anchors). | Mixed reality (anatomy on a real table) is a strong demo for clinical teams. |
| Mesh loading | **glTFast** (`com.unity.cloud.gltfast`) | Runtime loading of per-structure glTF/GLB from the backend; fast, URP-compatible. |
| JSON | `com.unity.nuget.newtonsoft-json` | Twin manifest, plans, measurement payloads. |
| Networking | `UnityWebRequest` + a small typed API client | REST to FastAPI. No realtime multiplayer in MVP. |
| UI | uGUI world-space canvases (XRI-compatible) | Most mature path for XR UI today. UI Toolkit for desktop-only panels is optional. |
| Testing | Unity Test Framework (already installed) | Edit-mode tests for coordinate conversion and data parsing; these are safety-relevant. |

**Remove or ignore for now:** Visual Scripting (not needed), `com.unity.ai.inference` (do **not** run clinical segmentation inside Unity; the doc is explicit that AI inference belongs in the backend). Multiplayer Center is not needed until Stage 3 collaboration.

---

## 2. Backend / pipeline stack (companion workspace)

Follows the doc's section 9, trimmed for a prototype:

| Layer | Prototype choice | Later |
|---|---|---|
| DICOM reading | `pydicom` + `SimpleITK` | Same |
| Segmentation | **TotalSegmentator** (liver, hepatic/portal veins) and a MONAI model for liver tumour, run offline | Fine-tuned MONAI models, uncertainty maps |
| Expert correction | **3D Slicer** as the correction tool in Stage 1 (export corrected masks as NIfTI/seg.nrrd) | In-app correction in the web app (OHIF/Cornerstone3D) |
| Mesh generation | VTK / `scikit-image` marching cubes + smoothing + decimation, export GLB per structure | Same, with quality metrics |
| Measurements | Python (`trimesh` / VTK) in **physical mm space** | Versioned, independently verified methods |
| API | FastAPI | + auth, RBAC, audit |
| Storage | Local filesystem + SQLite in Stage 1 | PostgreSQL + object storage (doc), Redis/Celery for jobs |
| Packaging | Docker Compose | Same |

### Prototype data (no real patient data until ethics/security are in place)
- **3D-IRCADb-01** (liver CT with tumours **and vessels** annotated) is the best fit for the liver-plus-vessels MVP.
- **LiTS** and **Medical Segmentation Decathlon** Task03 (Liver) / Task08 (Hepatic Vessel) for more cases.
- Check each dataset's licence and terms before use, especially for anything beyond research.

---

## 3. Proposed workspace layout

```
D:\Cut_Before_You_Cut_XR\              (companion workspace, git repo #1 or monorepo root)
  docs\                                plan, ADRs, data-contract spec, validation notes
  pipeline\                            Python: DICOM -> masks -> meshes -> twin package
  backend\                             FastAPI service (twin, plans, measurements)
  contracts\                           JSON Schemas shared by backend, Unity, future web app
  tools\                               scripts (sample-case download, build helpers)
  sample_cases\                        .gitignored; generated twin packages for testing

D:\Unity\Projects\Cut_Before_You_Cut_XR\   (Unity client)
  Assets\_Project\
    Scripts\Runtime\
      Core\          app state, service locator, config
      Data\          DTOs generated from /contracts, API client
      Twin\          TwinLoader, StructureNode, coordinate conversion
      Interaction\   grab/scale, visibility, cutting-plane manipulator
      Rehearsal\     plane preview, clip/cap rendering, plan editing
      RiskRadar\     display of backend measurements (no computation)
      UI\            world-space panels, labels, legends, disclaimers
    Scripts\Tests\   edit-mode tests (coordinates, parsing)
    Shaders\         clip-plane + capping (stencil) shader for URP
    Scenes\          Bootstrap, CaseViewer_XR, CaseViewer_Desktop
    Prefabs\ Materials\ Settings\
```

Recommendation: one git repo for the workspace, a separate repo (with Git LFS and a Unity `.gitignore`) for the Unity project, or a monorepo if you'd rather keep everything together. See Q6.

---

## 4. Core architecture

### 4.1 The twin package (the contract everything shares)
The backend produces one immutable, versioned package per twin version:

```
twin_<caseId>_v<N>/
  manifest.json        case id, twin version, source study UIDs (pseudonymised),
                       coordinate frame, units (mm), review status per structure,
                       pipeline + model versions, created_at, checksums
  structures/
    liver.glb, tumor_01.glb, portal_vein.glb, hepatic_veins.glb, ...
  measurements.json    backend-computed volumes, distances (method + version)
  plans/               saved scenarios (planes + backend results)
```

Unity, a future web app and reports all read this same package. That is how the doc's "shared twin across web and VR" is met.

### 4.2 Coordinate frames (highest-risk technical area)
- DICOM patient space is **LPS, millimetres, right-handed**. Unity is **left-handed, Y-up, metres**.
- Define exactly **one** conversion (`PatientToUnity`) in one file, with the inverse, and unit tests using a synthetic phantom with known landmarks.
- Meshes are exported in patient mm. Unity applies the conversion plus a **display scale** (anatomy can be shown enlarged), and the display scale is **never** used in any number shown to a user.
- Any plane edited in Unity is converted back to patient mm before being sent to the backend.

### 4.3 Measurement authority
| Shown in Unity | Source | Label |
|---|---|---|
| Volumes, distances, resection/remnant estimates | Backend | Value + method + version + review status |
| Live preview while dragging a plane | Unity (approximate) | Clearly marked "preview, not a measurement" |
| Final value for a saved plan | Backend recalculation | Replaces the preview |

### 4.4 Virtual cutting in Unity
- **Preview:** a URP shader clipping each structure by up to N planes, with stencil-based capping so cut faces look solid, and a colour split of "resected" vs "remnant".
- **Commit:** the plane (point + normal in patient mm) is sent to the backend, which does the real mesh split/volume calculation and returns results plus optional new GLBs.
- Avoids runtime CSG/mesh slicing in Unity for MVP (slow on standalone headsets, and not authoritative anyway).

### 4.5 Unity runtime modules
`AppBootstrap` → `CaseService` (API) → `TwinLoader` (glTFast, async, per-structure) → `TwinRoot` (holds `StructureNode`s with id, type, colour, review status) → interaction systems (`ManipulationController`, `VisibilityPanel`, `CuttingPlaneTool`, `PlanPanel`, `RiskRadarPanel`) → `SafetyBanner` (always-visible "research prototype, not for clinical use").

---

## 5. Milestones

Durations assume one developer working part-time-to-full-time; adjust once Q7 is answered.

### M0. Foundations (about 1 week)
- Git repos, Unity `.gitignore`, Git LFS for binaries.
- Install XR Plug-in Management, OpenXR, XRI 3.x (+ Starter Assets), XR Hands, glTFast, Newtonsoft JSON; vendor package per Q1.
- XR Origin scene that runs on the target headset (and in the XR Device Simulator in-editor).
- `contracts/` with first JSON Schemas for `manifest.json` and `measurements.json`.
- **Exit:** empty XR scene deploys to the headset; schemas reviewed.

### M1. Offline twin pipeline (about 2 to 3 weeks)
- Python pipeline: load a 3D-IRCADb CT → validate (orientation, spacing, slice gaps, metadata) → segment (or use reference labels first) → correct in 3D Slicer → mesh (smooth + decimate to a headset budget) → write twin package.
- Coordinate round-trip tests with a synthetic phantom.
- **Exit:** a reproducible command produces a twin package for at least 3 cases.

### M2. XR twin viewer (about 2 weeks) ← first demo
- Load a twin package from disk, then via a minimal FastAPI endpoint.
- Grab / rotate / scale the anatomy; per-structure visibility, transparency, colour legend; labels.
- Tabletop placement with passthrough if Q3 = mixed reality.
- Desktop (non-XR) mode in the same build for laptops.
- **Exit:** surgeon-style walkthrough: load case, isolate tumour, see vessels, all at 72 fps+ on device.

### M3. Measurements and Risk Radar display (about 2 weeks)
- Backend: structure volumes, tumour-to-vessel minimum distances, liver-surface margins.
- Unity: point-to-point ruler (preview) and a Risk Radar panel showing backend values with method/provenance, and highlighting the closest-point pair in 3D.
- **Exit:** values match an independent calculation (e.g. 3D Slicer) within an agreed tolerance on test cases.

### M4. Virtual resection rehearsal (about 3 weeks)
- Cutting-plane tool (controllers and hand pinch): place, rotate, nudge, lock.
- Clip/cap shader preview; resected vs remnant colouring.
- Commit plane → backend computes resected and remnant liver volume and % remnant → shown in Unity.
- Save as a named, reversible scenario.
- **Exit:** create a plan in XR and get backend volumes back in under ~5 s for a typical case.

### M5. Multi-plan comparison, versioning and reporting (about 2 to 3 weeks)
- Multiple plans per twin version; side-by-side or toggle comparison in XR and desktop.
- Twin versions and plan revisions are immutable; audit log of who/what/when (local auth is fine at this stage).
- Report export (PDF + JSON) from the backend with source data, review status and limitations.
- **Exit:** the doc's full MVP list (section 12) is covered end to end for liver CT.

### M6. Hardening (ongoing from M3)
- Performance budgets (draw calls, triangles per structure, GLB size), loading progress, error states.
- Accessibility and comfort: seated mode, no forced locomotion, readable text sizes.
- Validation pack: segmentation metrics (Dice, HD95) against reference labels, measurement error tables, coordinate tests.

### Later (doc Stages 2 to 5, not planned in detail)
React + OHIF web workspace, in-app segmentation correction, PostgreSQL/object storage, RBAC and encryption, collaborative multi-user XR sessions, patient-friendly explanatory view, hospital partnerships, regulatory assessment (CDSCO in India), other organs.

---

## 6. MVP scope for this project

**In:** liver CT only; 3D-IRCADb/LiTS-class public data; liver, tumour(s), portal and hepatic veins; offline segmentation with Slicer correction; twin package with provenance; XR + desktop viewer; backend measurements; planar resection with volume estimates; multiple plans and comparison; PDF/JSON report; versioning and a simple audit log.

**Out (deferred, per the doc):** MRI, other organs, curved/freeform cut surfaces, physiological simulation (blood flow, tissue mechanics), autonomous recommendations, multiplayer XR, PACS integration, real patient data, any clinical use.

---

## 7. Risks specific to the XR build

| Risk | Mitigation |
|---|---|
| Coordinate/handedness bugs silently mirror anatomy (left/right liver swap) | Single conversion function, phantom tests, on-screen orientation marker (R/L, A/P, S/I) always visible. |
| Mesh too heavy for a standalone headset | Per-structure decimation targets in the pipeline; LOD; measure on device in M2. |
| Users trust preview numbers | Preview values visually distinct and labelled; only backend values appear in plans and reports. |
| Cut preview looks wrong at caps/thin vessels | Stencil capping per structure; test with vessels early in M4. |
| Scope creep toward the full platform | Hold to section 6; anything else goes to "Later". |
| Package churn (XR packages change quickly on Unity 6) | Pin versions in `manifest.json`; upgrade deliberately. |
| Data privacy | Public datasets only in the prototype; pseudonymise anything else; no PHI in Unity logs. |

---

## 8. Open questions (yours to decide)

> **Decided 2026-11-29:** the user approved all defaults below (Meta Quest 3, XR-first, mixed reality, controllers + hands, files first then FastAPI, separate repos, solo dev with first demo at end of M2, public datasets only).

| # | Question | My default if you don't decide |
|---|---|---|
| **Q1** | **Target headset?** Meta Quest 3/3S (standalone), PC VR (e.g. Quest via Link, Index), Apple Vision Pro, HoloLens 2/Magic Leap 2, or other. | **Meta Quest 3** standalone via OpenXR, with Link for fast iteration. |
| **Q2** | Build order: **XR-first** (this plan) or the doc's **web-first** order with Unity later? | XR-first, but backend-authoritative so the web app slots in later. |
| **Q3** | Fully immersive VR, or **mixed reality** (anatomy on a real table via passthrough)? | Mixed reality on Quest 3, with a VR fallback. |
| **Q4** | Do you need hand tracking, or are controllers fine for MVP? | Both supported via XRI; controllers are primary. |
| **Q5** | Is a Python backend in scope for you now, or should M1 to M2 run purely from files on disk? | Files first (M2), FastAPI by M3. |
| **Q6** | Repo layout: two repos or one monorepo? Hosting (GitHub)? | One GitHub monorepo for the workspace; Unity project in its own repo with LFS. |
| **Q7** | Team and timeline: who builds what, and is there a demo date? | Solo developer; first XR demo at end of M2. |
| **Q8** | Do you have access to any hospital/clinical partner, or public datasets only for now? | Public datasets only. |

---

## 9. Immediate next steps (once Q1 is answered)

1. Initialise git for both folders (Unity `.gitignore`, LFS).
2. Add the XR packages from section 1 and the headset vendor package; configure OpenXR interaction profiles.
3. Create `Bootstrap` and `CaseViewer_XR` scenes with an XR Origin and deploy to the headset.
4. Scaffold `pipeline/` and `contracts/` in this workspace and produce the first twin package from one 3D-IRCADb case.
