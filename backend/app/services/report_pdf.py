import io
import json
from datetime import datetime, timezone
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.correlation import build_correlation_graph
from app.services.timeline import build_timeline

NAVY = colors.HexColor("#0F2557")
NAVY_LIGHT = colors.HexColor("#EFF4FC")
SLATE = colors.HexColor("#475569")
BORDER = colors.HexColor("#CBD5E1")
GREEN = colors.HexColor("#047857")
AMBER = colors.HexColor("#B45309")
RED = colors.HexColor("#B91C1C")


def _safe(val: Any, max_len: int | None = None) -> str:
    txt = str(val if val is not None else "")
    if max_len and len(txt) > max_len:
        txt = txt[:max_len].rstrip() + "…"
    return escape(txt)


def _fmt_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def _header_footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    w, h = letter
    canvas.setFont("Helvetica-Bold", 8)
    canvas.setFillColor(NAVY)
    canvas.drawString(0.55 * inch, h - 0.4 * inch, "FORENSIQ — DIGITAL FORENSIC INVESTIGATION REPORT")
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(SLATE)
    canvas.drawRightString(w - 0.55 * inch, h - 0.4 * inch, "CONFIDENTIAL")
    canvas.setStrokeColor(BORDER)
    canvas.line(0.55 * inch, h - 0.46 * inch, w - 0.55 * inch, h - 0.46 * inch)

    canvas.line(0.55 * inch, 0.52 * inch, w - 0.55 * inch, 0.52 * inch)
    canvas.drawString(0.55 * inch, 0.36 * inch, "Originals preserved read-only | Duplicate files excluded from independent corroboration")
    canvas.drawRightString(w - 0.55 * inch, 0.36 * inch, f"Page {doc.page}")
    canvas.restoreState()


def generate_forensic_report_pdf(conn: Any, case_id: str) -> tuple[bytes, str]:
    case_row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if not case_row:
        raise ValueError("Case not found")

    ev_rows = conn.execute(
        "SELECT * FROM evidence_files WHERE case_id = ? ORDER BY uploaded_at ASC",
        (case_id,),
    ).fetchall()
    dup_rows = conn.execute(
        """
        SELECT d.*, s.original_filename AS src_name, m.original_filename AS mtc_name
        FROM duplicate_pairs d
        JOIN evidence_files s ON s.id = d.source_evidence_id
        JOIN evidence_files m ON m.id = d.matched_evidence_id
        WHERE d.case_id = ?
        ORDER BY d.duplicate_type ASC, d.similarity_score DESC
        """,
        (case_id,),
    ).fetchall()
    query_rows = conn.execute(
        "SELECT * FROM query_history WHERE case_id = ? ORDER BY created_at DESC LIMIT 20",
        (case_id,),
    ).fetchall()
    note_rows = conn.execute(
        "SELECT * FROM investigator_notes WHERE case_id = ? ORDER BY created_at DESC",
        (case_id,),
    ).fetchall()
    custody_rows = conn.execute(
        "SELECT * FROM chain_of_custody WHERE case_id = ? ORDER BY created_at DESC LIMIT 30",
        (case_id,),
    ).fetchall()

    corr = build_correlation_graph(conn, case_id)
    tl = build_timeline(conn, case_id)

    # Latest integrity status per evidence file
    integrity_map: dict[str, dict[str, Any]] = {}
    for ev in ev_rows:
        lg = conn.execute(
            "SELECT verified, actual_sha256, checked_at FROM integrity_logs WHERE evidence_id = ? ORDER BY checked_at DESC LIMIT 1",
            (ev["id"],),
        ).fetchone()
        if lg is None:
            integrity_map[ev["id"]] = {"status": "UNCHECKED", "checked_at": "Never"}
        elif lg["verified"]:
            integrity_map[ev["id"]] = {"status": "VERIFIED", "checked_at": lg["checked_at"][:19].replace("T", " ")}
        elif lg["actual_sha256"] == "MISSING_FILE":
            integrity_map[ev["id"]] = {"status": "MISSING", "checked_at": lg["checked_at"][:19].replace("T", " ")}
        else:
            integrity_map[ev["id"]] = {"status": "TAMPERED", "checked_at": lg["checked_at"][:19].replace("T", " ")}

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.68 * inch,
        bottomMargin=0.68 * inch,
        title=f"FORENSIQ Report - {case_row['case_number']}",
    )

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle("FTitle", parent=styles["Title"], textColor=NAVY, fontSize=20, alignment=0, spaceAfter=4)
    s_h2 = ParagraphStyle("FH2", parent=styles["Heading2"], textColor=NAVY, fontSize=13, spaceBefore=14, spaceAfter=6)
    s_h3 = ParagraphStyle("FH3", parent=styles["Heading3"], textColor=NAVY, fontSize=10.5, spaceBefore=8, spaceAfter=4)
    s_body = ParagraphStyle("FBody", parent=styles["Normal"], fontSize=9, leading=12.5, textColor=colors.HexColor("#0F172A"))
    s_small = ParagraphStyle("FSmall", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=SLATE)
    s_mono = ParagraphStyle("FMono", parent=styles["Normal"], fontName="Courier", fontSize=6.8, leading=8.8, textColor=colors.HexColor("#1E293B"))
    s_callout_conf = ParagraphStyle("FConf", parent=s_body, backColor=colors.HexColor("#ECFDF5"), borderPadding=6, borderColor=GREEN, borderWidth=0.6)
    s_callout_ai = ParagraphStyle("FAi", parent=s_body, backColor=colors.HexColor("#FFFBEB"), borderPadding=6, borderColor=AMBER, borderWidth=0.6)

    story: list[Any] = []
    gen_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # --- 1. Case Header & Executive Summary ---
    story.append(Paragraph(f"FORENSIQ Investigation Report: {_safe(case_row['case_number'])}", s_title))
    story.append(Paragraph(f"<b>{_safe(case_row['title'])}</b>", ParagraphStyle("Sub", parent=s_body, fontSize=11, textColor=SLATE, spaceAfter=8)))
    story.append(HRFlowable(width="100%", thickness=1.5, color=NAVY, spaceAfter=10))

    meta_tbl = Table(
        [
            [Paragraph("<b>Case Number</b>", s_small), Paragraph(_safe(case_row["case_number"]), s_body),
             Paragraph("<b>Status</b>", s_small), Paragraph(_safe(case_row["status"]), s_body)],
            [Paragraph("<b>Lead Investigator</b>", s_small), Paragraph(_safe(case_row["investigator"]), s_body),
             Paragraph("<b>Report Generated</b>", s_small), Paragraph(gen_ts, s_body)],
            [Paragraph("<b>Evidence Files</b>", s_small), Paragraph(str(len(ev_rows)), s_body),
             Paragraph("<b>Duplicate Pairs</b>", s_small), Paragraph(str(len(dup_rows)), s_body)],
            [Paragraph("<b>Timeline Events</b>", s_small), Paragraph(str(tl.total_events), s_body),
             Paragraph("<b>Graph Entities</b>", s_small), Paragraph(str(corr.stats.get("total_entities", 0)), s_body)],
        ],
        colWidths=[1.35 * inch, 2.3 * inch, 1.35 * inch, 2.4 * inch],
    )
    meta_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 8))
    if case_row["description"]:
        story.append(Paragraph(f"<b>Case Scope:</b> {_safe(case_row['description'])}", s_body))
        story.append(Spacer(1, 6))

    story.append(Paragraph(
        "<b>Epistemic Classification Notice:</b> This report strictly separates "
        "<b>[INVESTIGATOR-CONFIRMED]</b> findings and notes from <b>[AI-GENERATED / UNCONFIRMED]</b> "
        "observations produced by automated retrieval and rule-based discrepancy checks. "
        "Exact SHA-256 duplicate files are excluded from independent corroboration, timelines, and graphs.",
        s_callout_ai,
    ))

    # --- 2. Evidence Inventory & Integrity Status ---
    story.append(Paragraph("1. Evidence Inventory, Cryptographic Hashes & Integrity Status", s_h2))
    ev_data = [[
        Paragraph("<b>Filename</b>", s_small),
        Paragraph("<b>Type / Size</b>", s_small),
        Paragraph("<b>SHA-256 Digest</b>", s_small),
        Paragraph("<b>Integrity</b>", s_small),
        Paragraph("<b>Dup Flag</b>", s_small),
    ]]
    for ev in ev_rows:
        imap = integrity_map[ev["id"]]
        st = imap["status"]
        st_color = "#047857" if st == "VERIFIED" else ("#B91C1C" if st in {"TAMPERED", "MISSING"} else "#64748B")
        ev_data.append([
            Paragraph(_safe(ev["original_filename"], 36), s_small),
            Paragraph(f"{_safe(ev['file_type'].upper())} · {_fmt_bytes(int(ev['file_size_bytes']))}", s_small),
            Paragraph(_safe(ev["sha256_hash"]), s_mono),
            Paragraph(f"<font color='{st_color}'><b>{st}</b></font><br/>{imap['checked_at']}", s_small),
            Paragraph("EXACT DUP" if ev["is_exact_duplicate"] else "Unique", s_small),
        ])
    ev_tbl = Table(ev_data, colWidths=[1.65 * inch, 0.9 * inch, 2.95 * inch, 1.1 * inch, 0.8 * inch], repeatRows=1)
    ev_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(ev_tbl)

    # --- 3. Duplicate & Near-Duplicate Groups (FOR05) ---
    story.append(Paragraph("2. Duplicate & Near-Duplicate Groups (FOR05)", s_h2))
    if not dup_rows:
        story.append(Paragraph("No exact or near-duplicate files were detected in this case.", s_body))
    else:
        dup_data = [[
            Paragraph("<b>Type</b>", s_small),
            Paragraph("<b>Canonical / Source</b>", s_small),
            Paragraph("<b>Matched Duplicate</b>", s_small),
            Paragraph("<b>Similarity / Δ</b>", s_small),
        ]]
        for d in dup_rows:
            sim_pct = f"{round(float(d['similarity_score']) * 100, 1)}%"
            dist_lbl = f" (Δ={d['hamming_distance']}/64)" if d["hamming_distance"] is not None else ""
            dup_data.append([
                Paragraph(_safe(d["duplicate_type"]), s_small),
                Paragraph(_safe(d["src_name"]), s_small),
                Paragraph(_safe(d["mtc_name"]), s_small),
                Paragraph(f"{sim_pct}{dist_lbl}", s_small),
            ])
        dup_tbl = Table(dup_data, colWidths=[1.4 * inch, 2.25 * inch, 2.25 * inch, 1.5 * inch], repeatRows=1)
        dup_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFFBEB")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(dup_tbl)

    # --- 4. Chronological Timeline ---
    story.append(PageBreak())
    story.append(Paragraph("3. Chronological Investigation Timeline (Normalized UTC)", s_h2))
    if not tl.events:
        story.append(Paragraph("No timestamped events were extracted from non-duplicate evidence.", s_body))
    else:
        tl_data = [[
            Paragraph("<b>Normalized UTC</b>", s_small),
            Paragraph("<b>Original Timestamp / TZ</b>", s_small),
            Paragraph("<b>Source & Ref</b>", s_small),
            Paragraph("<b>Event Summary</b>", s_small),
        ]]
        for ev in tl.events[:45]:
            tl_data.append([
                Paragraph(f"<b>{_safe(ev.normalized_utc)}</b><br/>{_safe(ev.category)}", s_small),
                Paragraph(f"{_safe(ev.original_timestamp)}<br/><i>{_safe(ev.original_timezone)}</i>", s_small),
                Paragraph(f"<b>{_safe(ev.source_filename, 28)}</b><br/>{_safe(ev.reference_label)}", s_small),
                Paragraph(_safe(ev.summary, 180), s_small),
            ])
        tl_tbl = Table(tl_data, colWidths=[1.35 * inch, 1.35 * inch, 1.45 * inch, 3.25 * inch], repeatRows=1)
        tl_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ]))
        story.append(tl_tbl)

    # --- 5. Investigator-Confirmed Findings vs AI-Generated Observations ---
    story.append(Paragraph("4. Findings: Investigator-Confirmed vs. AI-Generated Observations", s_h2))

    confirmed_contras = [c for c in corr.contradictions if c.review_status == "CONFIRMED_CONTRADICTION"]
    possible_contras = [c for c in corr.contradictions if c.review_status == "POSSIBLE_DISCREPANCY"]

    story.append(Paragraph("4A. [INVESTIGATOR-CONFIRMED] Confirmed Contradictions & Notes", s_h3))
    if not confirmed_contras and not note_rows:
        story.append(Paragraph("No contradictions have been confirmed by an investigator and no investigator notes are recorded yet.", s_callout_conf))
    else:
        for c in confirmed_contras:
            story.append(Paragraph(
                f"<b>[CONFIRMED CONTRADICTION · {_safe(c.category)}] {_safe(c.entity)}</b><br/>"
                f"{_safe(c.summary)}<br/>"
                f"<i>Why it conflicts:</i> {_safe(c.explanation)}<br/>"
                f"<b>Source A:</b> {_safe(c.evidence_a.get('source_filename'))} ({_safe(c.evidence_a.get('reference_label'))}) — “{_safe(c.evidence_a.get('excerpt'), 160)}”<br/>"
                f"<b>Source B:</b> {_safe(c.evidence_b.get('source_filename'))} ({_safe(c.evidence_b.get('reference_label'))}) — “{_safe(c.evidence_b.get('excerpt'), 160)}”<br/>"
                f"<i>Reviewed by {_safe(c.reviewed_by or 'Investigator')} at {_safe((c.reviewed_at or '')[:19])}: {_safe(c.reviewer_note)}</i>",
                s_callout_conf,
            ))
            story.append(Spacer(1, 5))

        for n in note_rows:
            story.append(Paragraph(
                f"<b>[INVESTIGATOR NOTE · {_safe(n['category'])}] {_safe(n['title'])}</b> "
                f"(by {_safe(n['author'])}, {_safe(n['created_at'][:19])})<br/>{_safe(n['content'])}",
                s_callout_conf,
            ))
            story.append(Spacer(1, 5))

    story.append(Spacer(1, 8))
    story.append(Paragraph("4B. [AI-GENERATED / UNCONFIRMED] Possible Discrepancies & ForensicQuery Logs", s_h3))
    if not possible_contras:
        story.append(Paragraph("No pending AI-flagged possible discrepancies.", s_body))
    else:
        for c in possible_contras:
            story.append(Paragraph(
                f"<b>[AI POSSIBLE DISCREPANCY · {_safe(c.severity)} · {_safe(c.category)}] {_safe(c.entity)}</b><br/>"
                f"{_safe(c.summary)}<br/>"
                f"<i>Analysis:</i> {_safe(c.explanation)}<br/>"
                f"<b>Citation A:</b> {_safe(c.evidence_a.get('source_filename'))} ({_safe(c.evidence_a.get('reference_label'))})<br/>"
                f"<b>Citation B:</b> {_safe(c.evidence_b.get('source_filename'))} ({_safe(c.evidence_b.get('reference_label'))})",
                s_callout_ai,
            ))
            story.append(Spacer(1, 5))

    if query_rows:
        story.append(Spacer(1, 6))
        story.append(Paragraph("<b>Logged ForensicQuery AI Responses (FOR06 — Grounded Citations):</b>", s_body))
        story.append(Spacer(1, 4))
        for q in query_rows[:10]:
            try:
                cits = json.loads(q["citations_json"] or "[]")
            except Exception:
                cits = []
            cit_refs = ", ".join(
                f"[{c.get('citation_id')}] {c.get('source_filename')} ({c.get('reference_label')})"
                for c in cits[:6]
            ) or "None (Insufficient Evidence)"
            suff_lbl = "GROUNDED" if q["sufficient_evidence"] else "INSUFFICIENT EVIDENCE"
            story.append(Paragraph(
                f"<b>Q:</b> {_safe(q['question'])} <i>[{suff_lbl} · conf {int(round(float(q['confidence_score']) * 100))}% · {_safe(q['retrieval_mode'])}]</i><br/>"
                f"<b>A:</b> {_safe(q['answer'], 380)}<br/>"
                f"<b>Verified Citations:</b> {_safe(cit_refs)}",
                s_small,
            ))
            story.append(Spacer(1, 5))

    # --- 6. Chain of Custody Summary ---
    story.append(Paragraph("5. Chain of Custody Audit Trail (Recent Actions)", s_h2))
    cust_data = [[
        Paragraph("<b>Action</b>", s_small),
        Paragraph("<b>Actor</b>", s_small),
        Paragraph("<b>Details</b>", s_small),
        Paragraph("<b>Timestamp (UTC)</b>", s_small),
    ]]
    for lg in custody_rows[:20]:
        cust_data.append([
            Paragraph(_safe(lg["action"]), s_small),
            Paragraph(_safe(lg["actor"]), s_small),
            Paragraph(_safe(lg["details"], 150), s_small),
            Paragraph(_safe(lg["created_at"][:19].replace("T", " ")), s_small),
        ])
    cust_tbl = Table(cust_data, colWidths=[1.45 * inch, 1.2 * inch, 3.45 * inch, 1.3 * inch], repeatRows=1)
    cust_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(cust_tbl)

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    filename = f"FORENSIQ_{case_row['case_number']}_Report.pdf"
    return buf.getvalue(), filename
