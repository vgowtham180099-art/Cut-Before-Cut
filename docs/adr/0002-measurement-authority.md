# ADR 0002: Backend is the source of measurement truth

Status: Accepted (2026-11-29)

## Context
The concept document (section 7) requires that medical image processing, AI inference and authoritative measurements run in backend services, and that Unity provides visualisation and interaction only.

## Decision
- Volumes, distances, margins, and resected/remnant estimates shown in plans and reports come **only** from the backend (`measurements.json`, plan results), each tagged with `method`, `method_version` and the twin version they were computed on.
- Unity may compute **preview** values while the user drags a tool. These are rendered in a visually distinct style, labelled "preview", and are never saved, exported or put in a report.
- Segmentation and AI inference never run inside Unity (`com.unity.ai.inference` is not used for clinical data).
- Every view shows a "Research prototype, not for clinical use" banner until validation and regulatory work (concept doc, section 13) is done.
