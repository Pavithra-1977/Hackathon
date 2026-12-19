import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status

from app.database import get_connection
from app.schemas import CaseCreate, CaseResponse, CaseUpdate
from app.services.preservation import log_custody, utc_now_iso

router = APIRouter(prefix="/api/cases", tags=["Cases"])


def _row_to_case(conn: Any, row: Any) -> CaseResponse:
    ev_stats = conn.execute(
        """
        SELECT COUNT(*) AS cnt, COALESCE(SUM(chunk_count), 0) AS chunks
        FROM evidence_files WHERE case_id = ?
        """,
        (row["id"],),
    ).fetchone()
    dup_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM duplicate_pairs WHERE case_id = ?",
        (row["id"],),
    ).fetchone()["cnt"]
    return CaseResponse(
        id=row["id"],
        case_number=row["case_number"],
        title=row["title"],
        description=row["description"] or "",
        investigator=row["investigator"] or "Lead Investigator",
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        evidence_count=ev_stats["cnt"] if ev_stats else 0,
        duplicate_count=dup_cnt,
        chunk_count=ev_stats["chunks"] if ev_stats else 0,
    )


def _generate_case_number(conn: Any) -> str:
    cnt = conn.execute("SELECT COUNT(*) AS cnt FROM cases").fetchone()["cnt"]
    return f"FRQ-{2026}-{cnt + 1:03d}"


@router.get("", response_model=list[CaseResponse])
def list_cases() -> list[CaseResponse]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM cases ORDER BY updated_at DESC").fetchall()
        return [_row_to_case(conn, r) for r in rows]


@router.post("", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
def create_case(payload: CaseCreate) -> CaseResponse:
    case_id = str(uuid.uuid4())
    now = utc_now_iso()
    with get_connection() as conn:
        case_number = (payload.case_number or "").strip() or _generate_case_number(conn)
        existing = conn.execute("SELECT id FROM cases WHERE case_number = ?", (case_number,)).fetchone()
        if existing:
            case_number = f"{case_number}-{uuid.uuid4().hex[:4].upper()}"
        conn.execute(
            """
            INSERT INTO cases (id, case_number, title, description, investigator, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'OPEN', ?, ?)
            """,
            (case_id, case_number, payload.title.strip(), payload.description.strip(), payload.investigator.strip(), now, now),
        )
        log_custody(
            conn,
            case_id,
            "CASE_CREATED",
            f"Case {case_number} ('{payload.title.strip()}') initialized.",
            actor=payload.investigator.strip(),
        )
        row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        return _row_to_case(conn, row)


@router.get("/{case_id}", response_model=CaseResponse)
def get_case(case_id: str) -> CaseResponse:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Case not found")
        return _row_to_case(conn, row)


@router.patch("/{case_id}", response_model=CaseResponse)
def update_case(case_id: str, payload: CaseUpdate) -> CaseResponse:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Case not found")
        title = payload.title.strip() if payload.title is not None else row["title"]
        desc = payload.description.strip() if payload.description is not None else row["description"]
        inv = payload.investigator.strip() if payload.investigator is not None else row["investigator"]
        st = payload.status if payload.status is not None else row["status"]
        now = utc_now_iso()
        conn.execute(
            """
            UPDATE cases SET title = ?, description = ?, investigator = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (title, desc, inv, st, now, case_id),
        )
        log_custody(
            conn,
            case_id,
            "CASE_UPDATED",
            f"Updated case metadata/status ({st}).",
            actor=inv,
        )
        updated = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        return _row_to_case(conn, updated)


@router.get("/{case_id}/custody")
def get_custody_logs(case_id: str, limit: int = 100) -> list[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Case not found")
        logs = conn.execute(
            """
            SELECT id, case_id, evidence_id, action, actor, details, created_at
            FROM chain_of_custody
            WHERE case_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (case_id, min(max(limit, 1), 500)),
        ).fetchall()
        return [dict(r) for r in logs]
