# M3 measurement cross-check

Backend values (mesh-based distances, voxel-count volumes) against an independent implementation
(SimpleITK shape statistics and Maurer distance maps on the voxel masks). Distance tolerance is one
voxel diagonal, because voxel and mesh surfaces legitimately differ by up to that much.

## twin_phantom_01_v1  (7/7 within tolerance, spacing [0.8, 0.8, 2.0] mm)

| Measurement | Backend | Independent | Difference | Tolerance | OK |
|---|---|---|---|---|---|
| volume_hepatic_veins | 5.24 mL | 5.24 | -0.0 | ±0.001 | yes |
| volume_liver | 967.762 mL | 967.762 | 0.0 | ±0.001 | yes |
| volume_portal_vein | 9.024 mL | 9.024 | -0.0 | ±0.001 | yes |
| volume_tumor_01 | 7.214 mL | 7.214 | -0.0 | ±0.001 | yes |
| min_distance_tumor_01_hepatic_veins | 19.41 mm | 20.0 | -0.59 | ±2.298 | yes |
| min_distance_tumor_01_portal_vein | 8.21 mm | 8.8 | -0.59 | ±2.298 | yes |
| surface_margin_tumor_01_liver | 28.14 mm | 26.497 | 1.643 | ±2.298 | yes |

## twin_ircadb_01_v1  (39/39 within tolerance, spacing [0.57, 0.57, 1.6] mm)

| Measurement | Backend | Independent | Difference | Tolerance | OK |
|---|---|---|---|---|---|
| volume_hepatic_artery | 59.742 mL | 59.742 | 0.0 | ±0.001 | yes |
| volume_hepatic_veins | 74.431 mL | 74.431 | 0.0 | ±0.001 | yes |
| volume_liver | 1489.41 mL | 1489.41 | 0.0 | ±0.001 | yes |
| volume_portal_vein | 53.821 mL | 53.821 | 0.0 | ±0.001 | yes |
| volume_tumor_01 | 84.389 mL | 84.389 | -0.0 | ±0.001 | yes |
| volume_tumor_02 | 7.519 mL | 7.519 | 0.0 | ±0.001 | yes |
| volume_tumor_03 | 3.739 mL | 3.739 | 0.0 | ±0.001 | yes |
| volume_tumor_04 | 2.526 mL | 2.526 | 0.0 | ±0.001 | yes |
| volume_tumor_05 | 10.098 mL | 10.098 | -0.0 | ±0.001 | yes |
| volume_tumor_06 | 0.398 mL | 0.398 | -0.0 | ±0.001 | yes |
| volume_tumor_07 | 2.716 mL | 2.716 | 0.0 | ±0.001 | yes |
| min_distance_tumor_01_hepatic_artery | 2.93 mm | 2.843 | 0.087 | ±1.792 | yes |
| min_distance_tumor_01_hepatic_veins | 0.0 mm | 0.57 | -0.57 | ±1.792 | yes |
| min_distance_tumor_01_portal_vein | 0.0 mm | 0.57 | -0.57 | ±1.792 | yes |
| surface_margin_tumor_01_liver | 0.0 mm | 0.0 | 0.0 | ±1.792 | yes |
| min_distance_tumor_02_hepatic_artery | 41.07 mm | 40.857 | 0.213 | ±1.792 | yes |
| min_distance_tumor_02_hepatic_veins | 8.94 mm | 9.102 | -0.162 | ±1.792 | yes |
| min_distance_tumor_02_portal_vein | 0.0 mm | 0.57 | -0.57 | ±1.792 | yes |
| surface_margin_tumor_02_liver | 0.0 mm | 0.0 | 0.0 | ±1.792 | yes |
| min_distance_tumor_03_hepatic_artery | 29.3 mm | 29.268 | 0.032 | ±1.792 | yes |
| min_distance_tumor_03_hepatic_veins | 10.26 mm | 9.93 | 0.33 | ±1.792 | yes |
| min_distance_tumor_03_portal_vein | 2.68 mm | 2.605 | 0.075 | ±1.792 | yes |
| surface_margin_tumor_03_liver | 3.52 mm | 2.785 | 0.735 | ±1.792 | yes |
| min_distance_tumor_04_hepatic_artery | 33.25 mm | 33.161 | 0.089 | ±1.792 | yes |
| min_distance_tumor_04_hepatic_veins | 0.0 mm | 0.57 | -0.57 | ±1.792 | yes |
| min_distance_tumor_04_portal_vein | 2.31 mm | 2.418 | -0.108 | ±1.792 | yes |
| surface_margin_tumor_04_liver | 6.94 mm | 5.837 | 1.103 | ±1.792 | yes |
| min_distance_tumor_05_hepatic_artery | 26.12 mm | 25.895 | 0.225 | ±1.792 | yes |
| min_distance_tumor_05_hepatic_veins | 0.0 mm | 0.57 | -0.57 | ±1.792 | yes |
| min_distance_tumor_05_portal_vein | 11.09 mm | 10.763 | 0.327 | ±1.792 | yes |
| surface_margin_tumor_05_liver | 0.0 mm | 0.0 | 0.0 | ±1.792 | yes |
| min_distance_tumor_06_hepatic_artery | 78.37 mm | 78.239 | 0.131 | ±1.792 | yes |
| min_distance_tumor_06_hepatic_veins | 15.83 mm | 15.62 | 0.21 | ±1.792 | yes |
| min_distance_tumor_06_portal_vein | 19.95 mm | 19.68 | 0.27 | ±1.792 | yes |
| surface_margin_tumor_06_liver | 0.0 mm | 0.0 | 0.0 | ±1.792 | yes |
| min_distance_tumor_07_hepatic_artery | 41.06 mm | 40.887 | 0.173 | ±1.792 | yes |
| min_distance_tumor_07_hepatic_veins | 11.01 mm | 10.814 | 0.196 | ±1.792 | yes |
| min_distance_tumor_07_portal_vein | 25.58 mm | 25.868 | -0.288 | ±1.792 | yes |
| surface_margin_tumor_07_liver | 0.0 mm | 0.0 | 0.0 | ±1.792 | yes |

## twin_ircadb_02_v1  (8/8 within tolerance, spacing [0.782, 0.782, 1.6] mm)

| Measurement | Backend | Independent | Difference | Tolerance | OK |
|---|---|---|---|---|---|
| volume_gallbladder | 10.672 mL | 10.672 | 0.0 | ±0.001 | yes |
| volume_liver | 1612.49 mL | 1612.49 | -0.0 | ±0.002 | yes |
| volume_portal_vein | 11.753 mL | 11.753 | -0.0 | ±0.001 | yes |
| volume_tumor_01 | 13.759 mL | 13.759 | 0.0 | ±0.001 | yes |
| volume_vena_cava | 51.168 mL | 51.168 | -0.0 | ±0.001 | yes |
| min_distance_tumor_01_portal_vein | 42.28 mm | 42.064 | 0.216 | ±1.945 | yes |
| min_distance_tumor_01_vena_cava | 20.96 mm | 20.573 | 0.387 | ±1.945 | yes |
| surface_margin_tumor_01_liver | 0.0 mm | 0.0 | 0.0 | ±1.945 | yes |

## twin_ircadb_04_v1  (9/9 within tolerance, spacing [0.742, 0.742, 2.0] mm)

| Measurement | Backend | Independent | Difference | Tolerance | OK |
|---|---|---|---|---|---|
| volume_hepatic_artery | 70.743 mL | 70.743 | 0.0 | ±0.001 | yes |
| volume_hepatic_veins | 158.657 mL | 158.657 | -0.0 | ±0.001 | yes |
| volume_liver | 1247.579 mL | 1247.579 | 0.0 | ±0.001 | yes |
| volume_portal_vein | 82.88 mL | 82.88 | 0.0 | ±0.001 | yes |
| volume_tumor_01 | 7.421 mL | 7.421 | 0.0 | ±0.001 | yes |
| min_distance_tumor_01_hepatic_artery | 27.56 mm | 27.186 | 0.374 | ±2.259 | yes |
| min_distance_tumor_01_hepatic_veins | 0.0 mm | 0.0 | 0.0 | ±2.259 | yes |
| min_distance_tumor_01_portal_vein | 0.0 mm | 0.0 | 0.0 | ±2.259 | yes |
| surface_margin_tumor_01_liver | 0.0 mm | 0.0 | 0.0 | ±2.259 | yes |
