"""Planning report (M5): one structured JSON document, rendered to PDF with ReportLab.

The report only restates stored, authoritative data (manifest, measurements, saved plan revisions, audit log).
It makes no recommendation and says so.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone

REPORT_VERSION = "2"

LIMITATIONS = [
    "Research prototype. Not clinically validated; must not be used to direct patient care.",
    "The digital twin is an imaging-derived anatomical model. It does not model blood flow, tissue mechanics, "
    "regeneration or post-operative outcomes.",
    "Segmentations come from the listed source and review status. Errors in the masks carry into every number.",
    "Volumes are voxel-based (partial-volume weighting at cut planes); distances are measured between smoothed "
    "surfaces. Expect differences of about one voxel against other tools.",
    "Resection plans are hypothetical geometric scenarios. The report contains no recommendation, threshold or "
    "risk score; interpretation is the responsibility of the clinical team.",
]


def compare_rows(plans: list[dict], labels: dict[str, str]) -> dict:
    """Side-by-side table of the latest revision of each plan."""
    tumour_ids = sorted({t["structure"] for p in plans for t in (p.get("results") or {}).get("tumours", [])})
    rows = []
    for p in plans:
        r = p.get("results") or {}
        tum = {t["structure"]: t for t in r.get("tumours", [])}
        rows.append({
            "plan_id": p["plan_id"],
            "name": p["name"],
            "revision": p["revision"],
            "created_at": p.get("created_at"),
            "author": p.get("author"),
            "planes": len(p.get("planes", [])),
            "resected_volume_ml": r.get("resected_volume_ml"),
            "remnant_volume_ml": r.get("remnant_volume_ml"),
            "remnant_fraction": r.get("remnant_fraction"),
            "tumours": {tid: {"status": tum[tid]["status"], "margin_to_cut_mm": tum[tid].get("margin_to_cut_mm"),
                              "fraction_resected": tum[tid]["fraction_resected"]} if tid in tum else None
                        for tid in tumour_ids},
            "transected_vessels": [v["structure"] for v in r.get("transected_vessels", [])],
            "warnings": r.get("warnings", []),
            "method": f"{r.get('method')} v{r.get('method_version')}",
        })
    return {"tumour_ids": tumour_ids, "labels": labels, "rows": rows}


def build(manifest: dict, measurements: dict, plans: list[dict], audit_entries: list[dict], audit_check: str,
          qc: dict | None = None, case_review: dict | None = None) -> dict:
    labels = {s["id"]: s["label"] for s in manifest["structures"]}
    return {
        "report_version": REPORT_VERSION,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "research_only": True,
        "case_id": manifest["case_id"],
        "twin": {
            "version": manifest["twin_version"],
            "parent_version": manifest.get("parent_twin_version"),
            "created_at": manifest["created_at"],
            "coordinate_frame": manifest["coordinate_frame"],
            "pipeline": manifest["pipeline"],
        },
        "source": manifest["source"],
        "structures": [{"id": s["id"], "label": s["label"], "type": s["type"], "review_status": s["review_status"],
                        "reviewer": s.get("reviewer"), "mesh_sha256": s.get("sha256"), "mask_sha256": s.get("mask_sha256")}
                       for s in manifest["structures"]],
        "measurements": measurements.get("measurements", []),
        "plans": plans,
        "comparison": compare_rows(plans, labels),
        "quality": None if qc is None else {k: v for k, v in qc.items() if not k.startswith("_") and k not in ("meshes",)},
        "case_review": case_review,
        "audit": {"check": audit_check, "recent": audit_entries[-15:]},
        "limitations": LIMITATIONS,
    }


def _fmt(v, unit="", digits=1):
    if v is None:
        return "-"
    return f"{v:.{digits}f}{(' ' + unit) if unit else ''}"


def to_pdf(rep: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8, leading=10)
    banner = ParagraphStyle("banner", parent=styles["BodyText"], fontSize=10, textColor=colors.HexColor("#8a4b00"),
                            backColor=colors.HexColor("#fff2d6"), borderPadding=4, leading=13)
    labels = rep["comparison"]["labels"]

    def table(data, widths=None):
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d3b4f")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b0b8c0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5f7")]),
        ]))
        return t

    story = [
        Paragraph(f"Cut Before You Cut: planning report, case {rep['case_id']}", styles["Title"]),
        Paragraph("RESEARCH PROTOTYPE - NOT FOR CLINICAL USE. Hypothetical geometric scenarios only; "
                  "no recommendation is made.", banner),
        Spacer(1, 4 * mm),
        Paragraph(f"Generated {rep['generated_at']} (report format v{rep['report_version']}). "
                  f"Twin v{rep['twin']['version']} created {rep['twin']['created_at']}, "
                  f"parent v{rep['twin']['parent_version'] or '-'}, pipeline {rep['twin']['pipeline'].get('version')}.", small),
        Spacer(1, 3 * mm),
        Paragraph("Source data", styles["Heading2"]),
    ]
    src = rep["source"]
    story.append(table([["Modality", "Dataset", "Voxel spacing (mm)", "Dimensions", "Segmentation"],
                        [src.get("modality", "-"), src.get("dataset", "-"),
                         " x ".join(f"{v:.3g}" for v in src.get("voxel_spacing_mm", [])) or "-",
                         " x ".join(str(v) for v in src.get("dimensions", [])) or "-",
                         Paragraph(rep["twin"]["pipeline"].get("segmentation_model", "-"), small)]]))
    warns = src.get("validation_warnings") or []
    story.append(Paragraph("Validation warnings: " + ("; ".join(warns) if warns else "none"), small))

    story += [Paragraph("Structures and review status", styles["Heading2"]),
              table([["Structure", "Type", "Review status", "Reviewer"]] +
                    [[s["label"], s["type"], s["review_status"], Paragraph(s.get("reviewer") or "-", small)]
                     for s in rep["structures"]], widths=[40 * mm, 20 * mm, 30 * mm, 80 * mm])]

    vols = [m for m in rep["measurements"] if m["kind"] == "volume"]
    dists = sorted([m for m in rep["measurements"] if m["kind"] != "volume"], key=lambda m: m["value"])
    story += [Paragraph("Measurements (backend, authoritative)", styles["Heading2"]),
              table([["Structure", "Volume", "Method"]] +
                    [[labels.get(m["structures"][0], m["structures"][0]), _fmt(m["value"], "mL"),
                      f"{m['method']} v{m['method_version']}"] for m in vols]),
              Spacer(1, 2 * mm),
              table([["Pair", "Distance", "Note"]] +
                    [[f"{labels.get(m['structures'][0], m['structures'][0])} - {labels.get(m['structures'][1], m['structures'][1])}",
                      _fmt(m["value"], "mm"), Paragraph("; ".join(m.get("warnings") or []) or "-", small)]
                     for m in dists[:25]], widths=[70 * mm, 25 * mm, 75 * mm])]
    if dists:
        story.append(Paragraph(f"Distance method: {dists[0]['method']} v{dists[0]['method_version']}", small))

    comp = rep["comparison"]
    story.append(Paragraph("Plan comparison (latest revision of each saved plan)", styles["Heading2"]))
    if not comp["rows"]:
        story.append(Paragraph("No saved plans for this twin version.", small))
    else:
        head = ["", *[f"{r['name']} (r{r['revision']})" for r in comp["rows"]]]
        body = [
            ["Resected", *[_fmt(r["resected_volume_ml"], "mL") for r in comp["rows"]]],
            ["Remnant", *[_fmt(r["remnant_volume_ml"], "mL") for r in comp["rows"]]],
            ["Remnant fraction", *[_fmt((r["remnant_fraction"] or 0) * 100, "%") for r in comp["rows"]]],
            ["Cut planes", *[str(r["planes"]) for r in comp["rows"]]],
        ]
        for tid in comp["tumour_ids"]:
            cells = []
            for r in comp["rows"]:
                t = r["tumours"].get(tid)
                if t is None:
                    cells.append("-")
                else:
                    m = t.get("margin_to_cut_mm")
                    cells.append(t["status"] + (f", {m:.1f} mm" if m is not None else ""))
            body.append([labels.get(tid, tid), *cells])
        body.append(["Cut crosses", *[Paragraph(", ".join(labels.get(v, v) for v in r["transected_vessels"]) or "-", small)
                                       for r in comp["rows"]]])
        story.append(table([head] + body))
        story.append(Paragraph(f"Resection method: {comp['rows'][0]['method']}", small))
        for r in comp["rows"]:
            if r["warnings"]:
                story.append(Paragraph(f"{r['name']}: " + " ".join(r["warnings"]), small))

    cr = rep.get("case_review")
    if cr:
        story += [Paragraph("Case review (generated from stored values; no external service)", styles["Heading2"]),
                  Paragraph(cr["case_summary"], small), Spacer(1, 2 * mm)]
        for o in cr["observations"]:
            story.append(Paragraph(f"<b>{o['topic']}.</b> {o['observation']} <i>Evidence: {o['evidence']} "
                                   f"Uncertainty: {o['uncertainty']}</i>", small))
        if cr["items_to_verify"]:
            story += [Paragraph("Items to verify", styles["Heading3"])] + [Paragraph("- " + i, small) for i in cr["items_to_verify"][:30]]
    q = rep.get("quality")
    if q:
        story += [Paragraph("Technical quality", styles["Heading2"]),
                  Paragraph(f"Overall {q['overall_status']}; {q['review_points']} of {q['max_points']} provisional review points. {q['notice']}", small),
                  table([["Category", "Status", "Points", "Findings"]] +
                        [[c["name"], c["status"], f"{c['review_points']}/{c['weight']}",
                          Paragraph(" ".join(c["findings"])[:600], small)] for c in q["categories"]],
                        widths=[26 * mm, 30 * mm, 16 * mm, 98 * mm])]
    story += [Paragraph("Audit trail", styles["Heading2"]), Paragraph(f"Integrity check: {rep['audit']['check']}", small)]
    if rep["audit"]["recent"]:
        story.append(table([["#", "When (UTC)", "Who", "Action", "Twin"]] +
                           [[str(e["seq"]), e["at"], e["actor"], e["action"], f"v{e['twin_version']}"] for e in rep["audit"]["recent"]]))
    story += [Paragraph("Limitations", styles["Heading2"])] + [Paragraph("- " + s, small) for s in rep["limitations"]]

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                      title=f"CBYC report {rep['case_id']}", author="Cut Before You Cut (research prototype)").build(story)
    return buf.getvalue()
