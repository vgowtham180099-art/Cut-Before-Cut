"""Case review: deterministic observations, items to verify and limitations (local; no external service).

Modelled on the LiverPlanner submission's review structure. Every statement is generated from stored backend
values and carries its evidence and an uncertainty note. Nothing here is a recommendation, ranking or risk score.
"""
from __future__ import annotations

LIMITATIONS = [
    "Research prototype; not clinically validated and not for patient care.",
    "Masks come from the stated source and review status. This review cannot judge anatomical correctness.",
    "Volumes are voxel-based; distances are measured between smoothed surfaces (about one voxel of uncertainty).",
    "Plans are hypothetical planar cuts. No tissue behaviour, blood supply, drainage or function is modelled.",
    "The quality index is a provisional engineering indicator for prioritising review, not a probability of error.",
    "All observations require review by a qualified clinician.",
]


def _ml(v) -> str:
    return f"{v:,.1f} mL"


def build_review(manifest: dict, measurements: dict, qc: dict | None, plans: list[dict]) -> dict:
    labels = {s["id"]: s["label"] for s in manifest["structures"]}
    types = {s["id"]: s["type"] for s in manifest["structures"]}
    meas = measurements.get("measurements", [])
    vol = {m["structures"][0]: m for m in meas if m["kind"] == "volume"}
    obs: list[dict] = []
    verify: list[str] = []

    liver_ml = vol["liver"]["value"] if "liver" in vol else None
    tumours = [sid for sid, t in types.items() if t == "tumor" and sid in vol]
    vessels = [sid for sid, t in types.items() if t == "vessel" and sid in vol]
    segments = sorted(sid for sid, t in types.items() if t == "segment" and sid in vol)

    # 1. anatomy overview
    if liver_ml:
        ev = [f"{vol['liver']['id']}={_ml(liver_ml)}"]
        text = f"The liver mask measures {_ml(liver_ml)}."
        if tumours:
            total = sum(vol[t]["value"] for t in tumours)
            ev.append("; ".join(f"{labels[t]}={_ml(vol[t]['value'])}" for t in tumours))
            text += (f" {len(tumours)} tumour mask(s) are present, {_ml(total)} together "
                     f"({100 * total / liver_ml:.1f}% of the liver mask volume).")
        else:
            text += " No tumour masks are present."
        obs.append({"topic": "Anatomy overview", "observation": text, "evidence": " | ".join(ev),
                    "uncertainty": "Voxel-derived volumes of masks whose anatomical accuracy has not been independently verified."})
    else:
        verify.append("No liver volume is available, so volume-based observations are missing.")

    # 2. tumour proximity (vessels and capsule)
    pairs = [m for m in meas if m["kind"] in ("min_distance", "surface_margin") and len(m["structures"]) == 2]
    contact = [m for m in pairs if m["value"] == 0.0 and m.get("warnings")]
    near = sorted([m for m in pairs if 0.0 < m["value"] <= 5.0], key=lambda m: m["value"])
    if pairs:
        vessel_contact = [m for m in contact if m["kind"] == "min_distance"]
        capsule = [m for m in contact if m["kind"] == "surface_margin"]
        parts = []
        if vessel_contact:
            parts.append(f"{len(vessel_contact)} tumour-vessel pair(s) have touching or overlapping masks "
                         f"({'; '.join(f'{labels[m['structures'][0]]}-{labels[m['structures'][1]]}' for m in vessel_contact[:6])}"
                         f"{'...' if len(vessel_contact) > 6 else ''})")
        if capsule:
            parts.append(f"{len(capsule)} tumour(s) reach the liver surface "
                         f"({', '.join(labels[m['structures'][0]] for m in capsule[:6])})")
        if near:
            m = near[0]
            parts.append(f"the closest non-touching pair is {labels[m['structures'][0]]} to {labels[m['structures'][1]]} "
                         f"at {m['value']:.1f} mm ({len(near)} pair(s) within 5 mm)")
        obs.append({
            "topic": "Tumour proximity to vessels and liver surface",
            "observation": ("; ".join(parts) + ".") if parts else "No tumour is within 5 mm of a vessel or the liver surface.",
            "evidence": f"{len(pairs)} distance measurements; method {pairs[0]['method']} v{pairs[0]['method_version']}.",
            "uncertainty": "Distances are surface-to-surface at about one voxel precision. Touching masks can reflect "
                           "partial-volume effects or segmentation boundaries rather than true contact.",
        })
        if vessel_contact:
            verify.append("Review tumour-vessel pairs whose masks touch (possible contact or segmentation overlap).")

    # 3. segments
    if segments and liver_ml:
        seg_total = sum(vol[s]["value"] for s in segments)
        obs.append({
            "topic": "Liver segment volumes",
            "observation": f"{len(segments)} segment mask(s): " + "; ".join(f"{labels[s]}={_ml(vol[s]['value'])}" for s in segments)
                           + f". Together {_ml(seg_total)} ({100 * seg_total / liver_ml:.1f}% of the liver mask).",
            "evidence": "; ".join(vol[s]["id"] for s in segments),
            "uncertainty": "Segment boundaries come from the stated segmentation source and are not verified against "
                           "individual vascular anatomy.",
        })

    # 4. saved plans
    for p in plans:
        r = p.get("results") or {}
        if not r:
            continue
        parts = [f"resected {_ml(r['resected_volume_ml'])}, remnant {_ml(r['remnant_volume_ml'])} "
                 f"({100 * r['remnant_fraction']:.1f}% of the liver mask)"]
        tum = r.get("tumours", [])
        if tum:
            by = {}
            for t in tum:
                by.setdefault(t["status"], []).append(labels.get(t["structure"], t["structure"]))
            parts.append("; ".join(f"{k}: {', '.join(v)}" for k, v in sorted(by.items())))
        if r.get("transected_vessels"):
            parts.append("cut crosses " + ", ".join(labels.get(v["structure"], v["structure"]) for v in r["transected_vessels"]))
        segs = [s for s in r.get("segments", []) if s["fraction_resected"] > 0.05]
        if segs:
            parts.append("segments affected: " + ", ".join(f"{labels.get(s['structure'], s['structure'])} {100 * s['fraction_resected']:.0f}%" for s in segs))
        obs.append({
            "topic": f"Plan: {p['name']} (r{p['revision']})",
            "observation": "; ".join(parts) + ".",
            "evidence": f"plan {p['plan_id']} r{p['revision']}; {r.get('method')} v{r.get('method_version')}.",
            "uncertainty": "Hypothetical planar cut on voxel masks; no remnant function, perfusion or drainage is modelled.",
        })
        for t in tum:
            if t["status"] == "split by cut":
                verify.append(f"Plan '{p['name']}': {labels.get(t['structure'], t['structure'])} is split by the cut.")
        for w in r.get("warnings", []):
            if "touches the cut" in w or "does not remove" in w or "whole liver" in w:
                verify.append(f"Plan '{p['name']}': {w}")
    if len(plans) >= 2:
        obs.append({
            "topic": "Plan comparison",
            "observation": "Remnant fraction by plan: " + "; ".join(
                f"{p['name']} {100 * p['results']['remnant_fraction']:.1f}%" for p in plans if p.get("results")) +
                           ". Listed in order of creation; no preference is implied.",
            "evidence": "latest saved revision of each plan",
            "uncertainty": "Remnant fraction is a volume ratio of masks, not a measure of remnant function.",
        })

    # 5. quality
    if qc:
        cats = ", ".join(f"{c['name']} {c['status']}" for c in qc["categories"])
        obs.append({"topic": "Technical quality", "observation": f"Overall {qc['overall_status']} "
                    f"({qc['review_points']} of {qc['max_points']} provisional review points). {cats}.",
                    "evidence": f"qc v{qc['qc_version']}", "uncertainty": qc["notice"]})
        for c in qc["categories"]:
            if c["status"] in ("REVIEW", "FAIL"):
                verify += [f"{c['name'].capitalize()}: {f}" for f in c["findings"][:5]]
    if not all("mask" in s for s in manifest["structures"]):
        verify.append("This twin has no voxel masks (view only): rebuild it to enable measurements and resection.")

    # de-duplicate, keep order
    seen, items = set(), []
    for v in verify:
        if v not in seen:
            seen.add(v)
            items.append(v)

    src = manifest["source"]
    summary = (f"Case {manifest['case_id']}, twin v{manifest['twin_version']} ({src.get('modality', 'CT')}, "
               f"{src.get('dataset', 'unspecified source')}). "
               + (f"Liver {_ml(liver_ml)}; " if liver_ml else "")
               + f"{len(tumours)} tumour(s), {len(vessels)} vessel structure(s)"
               + (f", {len(segments)} liver segment(s)" if segments else "")
               + f". {len(plans)} saved plan(s). "
               + (f"Technical quality: {qc['overall_status']}. " if qc else "")
               + f"{len(items)} item(s) flagged for verification. Research prototype: for review by qualified clinicians only.")
    return {"review_version": "1", "case_summary": summary, "observations": obs, "items_to_verify": items,
            "limitations": LIMITATIONS, "generated_by": "deterministic rules on stored backend values (no external service)",
            "external_ai_used": False}
