# Offline twin pipeline (M1)

CT + structure masks → validated volume → meshes in DICOM LPS mm → measurements → immutable twin package.
**Research prototype, not for clinical use.**

## Setup (once)
```powershell
cd D:\Cut_Before_You_Cut_XR\pipeline
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python -m pytest -q
```

## Commands
```powershell
# synthetic phantom with analytically known geometry (no patient data)
.venv\Scripts\python -m cbyc_pipeline.cli phantom
.venv\Scripts\python -m cbyc_pipeline.cli build --ct ..\sample_cases\_raw\phantom_01\ct.nii.gz --labels ..\sample_cases\_raw\phantom_01\labels --case-id phantom_01

# one extracted 3D-IRCADb-01 patient folder (e.g. 3Dircadb1.1)
.venv\Scripts\python -m cbyc_pipeline.cli ircadb --patient D:\data\3Dircadb1.1 --case-id ircadb_01
```

Labels folder convention: `<structure_id>.nii.gz` (or `.nrrd`, `.mha`, or a DICOM mask folder) plus optional
`review.json`. Supported ids: `liver`, `tumor_NN`, `portal_vein`, `hepatic_veins`, `hepatic_artery`, `vena_cava`,
`gallbladder`. Masks corrected in 3D Slicer (Segment Editor → export segment as labelmap/NIfTI) can be dropped in
and rebuilt; each rebuild creates a new twin version and never edits an earlier one.

## Stages
| Stage | Module | Notes |
|---|---|---|
| load | `volume_io.py` | DICOM series or NIfTI/NRRD/MHA; SimpleITK keeps everything in LPS mm |
| validate | `validate.py` | errors stop the build; warnings go into `manifest.source.validation_warnings` |
| labels | `volume_io.load_mask` | resampled onto the CT grid (nearest neighbour) if needed |
| mesh | `mesh.py` | marching cubes in voxel index space → LPS via origin/spacing/direction; Taubin smoothing; quadric decimation to per-structure budgets; outward normals enforced |
| measure | `measure.py` | **authoritative** (ADR 0002): voxel-count volumes; surface distances (KD-tree candidates + exact projection); touch/crossing from voxel masks |
| package | `package.py` | GLBs in glTF (-L,S,P) m (ADR 0001), manifest + measurements validated against `contracts/schemas`, UIDs hashed, versions immutable |

## Verified accuracy (synthetic phantom, 0.8 × 0.8 × 2.0 mm)
| Quantity | Exact | Pipeline |
|---|---|---|
| Liver volume | 967.61 mL | 967.76 mL (+0.02%) |
| Tumour volume | 7.238 mL | 7.214 mL (−0.3%) |
| Tumour ↔ portal vein gap | 8.00 mm | 8.21 mm |
| Tumour ↔ hepatic vein gap | 19.00 mm | 19.41 mm |
| Tumour ↔ liver capsule | 28.09 mm | 28.14 mm |
| GLB centroid in Unity (glTFast) | — | within 0.02 mm of ADR 0001 position, not mirrored |

Also tested with a flipped (negative determinant) and 20° oblique acquisition. Mesh volumes are a few percent
smaller than voxel volumes for small structures (smoothing), which is why reported volumes use voxel counts;
the M4 resection engine should split the voxel mask, not the display mesh.
