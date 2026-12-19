import uuid
from fastapi import APIRouter, HTTPException, Query, Response, status

from app.database import get_connection
from app.routers.cases import _row_to_case
from app.schemas import (
    CaseDashboardResponse,
    ContradictionReviewRequest,
    CorrelationResponse,
    CustodyLogItem,
    InvestigatorNoteCreate,
    InvestigatorNoteItem,
    TimelineResponse,
)
from app.services.correlation import build_correlation_graph
from app.services.preservation import log_custody, utc_now_iso
from app.services.report_pdf import generate_forensic_report_pdf
from app.services.timeline import build_timeline

router = APIRouter(tags=["Analysis & Dashboard"])


@router.get("/api/timeline", response_model=TimelineResponse)
def get_cross_case_timeline(
    case_id: str | None = Query(default=None),
    source_filename: str | None = Query(default=None),
    category: str | None = Query(default=None),
    start_time: str | None = Query(default=None),
    end_time: str | None = Query(default=None),
    include_date_only: bool = Query(default=True),
) -> TimelineResponse:
    with get_connection() as conn:
        return build_timeline(
            conn,
            case_id=case_id or None,
            source_filename=source_filename,
            category=category,
            start_time=start_time,
            end_time=end_time,
            include_date_only=include_date_only,
        )


@router.get("/api/cases/{case_id}/correlation", response_model=CorrelationResponse)
def get_correlation(case_id: str) -> CorrelationResponse:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        return build_correlation_graph(conn, case_id)


@router.post("/api/cases/{case_id}/contradictions/{contradiction_id}/review")
def review_contradiction(
    case_id: str,
    contradiction_id: str,
    payload: ContradictionReviewRequest,
) -> dict[str, str]:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO contradiction_reviews (contradiction_id, case_id, review_status, reviewer_note, reviewed_by, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(contradiction_id) DO UPDATE SET
                review_status = excluded.review_status,
                reviewer_note = excluded.reviewer_note,
                reviewed_by = excluded.reviewed_by,
                reviewed_at = excluded.reviewed_at
            """,
            (
                contradiction_id,
                case_id,
                payload.review_status,
                payload.reviewer_note.strip(),
                payload.reviewed_by.strip() or "Lead Investigator",
                now,
            ),
        )
        log_custody(
            conn,
            case_id,
            "CONTRADICTION_REVIEWED",
            f"Marked {contradiction_id} as {payload.review_status}. Note: {payload.reviewer_note.strip()[:120]}",
            actor=payload.reviewed_by.strip() or "Lead Investigator",
        )
        return {
            "contradiction_id": contradiction_id,
            "review_status": payload.review_status,
            "reviewed_at": now,
        }


@router.get("/api/cases/{case_id}/timeline", response_model=TimelineResponse)
def get_timeline(
    case_id: str,
    evidence_id: str | None = Query(default=None),
    source_filename: str | None = Query(default=None),
    category: str | None = Query(default=None),
    start_time: str | None = Query(default=None),
    end_time: str | None = Query(default=None),
    include_date_only: bool = Query(default=True),
) -> TimelineResponse:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        return build_timeline(
            conn,
            case_id=case_id,
            evidence_id=evidence_id,
            source_filename=source_filename,
            category=category,
            start_time=start_time,
            end_time=end_time,
            include_date_only=include_date_only,
        )


@router.get("/api/cases/{case_id}/notes", response_model=list[InvestigatorNoteItem])
def list_notes(case_id: str) -> list[InvestigatorNoteItem]:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        rows = conn.execute(
            "SELECT * FROM investigator_notes WHERE case_id = ? ORDER BY created_at DESC",
            (case_id,),
        ).fetchall()
        return [InvestigatorNoteItem(**dict(r)) for r in rows]


@router.post("/api/cases/{case_id}/notes", response_model=InvestigatorNoteItem, status_code=status.HTTP_201_CREATED)
def create_note(case_id: str, payload: InvestigatorNoteCreate) -> InvestigatorNoteItem:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        note_id = str(uuid.uuid4())
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO investigator_notes (id, case_id, title, content, category, author, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                note_id,
                case_id,
                payload.title.strip(),
                payload.content.strip(),
                payload.category,
                payload.author.strip() or "Lead Investigator",
                now,
            ),
        )
        log_custody(
            conn,
            case_id,
            "INVESTIGATOR_NOTE_ADDED",
            f"Added [{payload.category}] note: '{payload.title.strip()[:100]}'",
            actor=payload.author.strip() or "Lead Investigator",
        )
        row = conn.execute("SELECT * FROM investigator_notes WHERE id = ?", (note_id,)).fetchone()
        return InvestigatorNoteItem(**dict(row))


@router.delete("/api/cases/{case_id}/notes/{note_id}")
def delete_note(case_id: str, note_id: str) -> dict[str, str]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT title FROM investigator_notes WHERE id = ? AND case_id = ?",
            (note_id, case_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Investigator note not found")
        conn.execute("DELETE FROM investigator_notes WHERE id = ? AND case_id = ?", (note_id, case_id))
        log_custody(
            conn,
            case_id,
            "INVESTIGATOR_NOTE_REMOVED",
            f"Removed investigator note: '{row['title'][:100]}'",
        )
        return {"deleted": note_id}


@router.get("/api/cases/{case_id}/report/pdf")
def download_report_pdf(case_id: str) -> Response:
    with get_connection() as conn:
        try:
            pdf_bytes, filename = generate_forensic_report_pdf(conn, case_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="Case not found")
        log_custody(
            conn,
            case_id,
            "REPORT_GENERATED",
            f"Generated forensic investigation PDF report '{filename}' ({len(pdf_bytes)} bytes).",
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


@router.get("/api/cases/{case_id}/dashboard", response_model=CaseDashboardResponse)
def get_dashboard(case_id: str) -> CaseDashboardResponse:
    with get_connection() as conn:
        case_row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="Case not found")

        case_obj = _row_to_case(conn, case_row)

        ev_rows = conn.execute(
            "SELECT id, file_type, file_size_bytes, chunk_count FROM evidence_files WHERE case_id = ?",
            (case_id,),
        ).fetchall()
        breakdown: dict[str, int] = {}
        total_bytes = 0
        total_chunks = 0
        verified_files = 0
        tampered_files = 0
        for r in ev_rows:
            ft = r["file_type"]
            breakdown[ft] = breakdown.get(ft, 0) + 1
            total_bytes += int(r["file_size_bytes"] or 0)
            total_chunks += int(r["chunk_count"] or 0)
            lg = conn.execute(
                "SELECT verified FROM integrity_logs WHERE evidence_id = ? ORDER BY checked_at DESC LIMIT 1",
                (r["id"],),
            ).fetchone()
            if lg is not None:
                if lg["verified"]:
                    verified_files += 1
                else:
                    tampered_files += 1

        dup_rows = conn.execute(
            "SELECT duplicate_type, COUNT(*) AS cnt FROM duplicate_pairs WHERE case_id = ? GROUP BY duplicate_type",
            (case_id,),
        ).fetchall()
        dup_map = {r["duplicate_type"]: int(r["cnt"]) for r in dup_rows}

        total_queries = conn.execute(
            "SELECT COUNT(*) AS cnt FROM query_history WHERE case_id = ?",
            (case_id,),
        ).fetchone()["cnt"]

        custody_rows = conn.execute(
            """
            SELECT id, case_id, evidence_id, action, actor, details, created_at
            FROM chain_of_custody
            WHERE case_id = ?
            ORDER BY created_at DESC
            LIMIT 12
            """,
            (case_id,),
        ).fetchall()

        corr = build_correlation_graph(conn, case_id)
        tl = build_timeline(conn, case_id)

        return CaseDashboardResponse(
            case=case_obj,
            total_files=len(ev_rows),
            total_bytes=total_bytes,
            total_chunks=total_chunks,
            file_type_breakdown=breakdown,
            exact_duplicate_pairs=dup_map.get("EXACT_SHA256", 0),
            near_duplicate_pairs=dup_map.get("NEAR_IMAGE_PHASH", 0),
            total_queries=total_queries,
            verified_files=verified_files,
            tampered_files=tampered_files,
            entity_count=int(corr.stats.get("total_entities", 0)),
            contradiction_count=int(corr.stats.get("contradictions_found", 0)),
            confirmed_contradiction_count=int(corr.stats.get("confirmed_contradictions", 0)),
            timeline_event_count=tl.total_events,
            recent_custody_logs=[CustodyLogItem(**dict(r)) for r in custody_rows],
        )
