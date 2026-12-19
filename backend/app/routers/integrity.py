import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.database import get_connection
from app.schemas import (
    IntegrityHistoryItem,
    IntegrityMonitorResponse,
    IntegrityStatusItem,
)
from app.services.preservation import log_custody, utc_now_iso, verify_file_integrity

router = APIRouter(prefix="/api/cases/{case_id}/integrity", tags=["Integrity Monitor"])


def _build_file_status(conn: Any, row: Any) -> IntegrityStatusItem:
    latest = conn.execute(
        """
        SELECT expected_sha256, actual_sha256, verified, checked_at
        FROM integrity_logs
        WHERE evidence_id = ?
        ORDER BY checked_at DESC
        LIMIT 1
        """,
        (row["id"],),
    ).fetchone()
    check_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM integrity_logs WHERE evidence_id = ?",
        (row["id"],),
    ).fetchone()["cnt"]

    stored = Path(row["stored_path"])
    exists_on_disk = stored.exists()
    is_read_only = False
    if exists_on_disk:
        try:
            mode = stored.stat().st_mode
            is_read_only = not bool(mode & 0o200)
        except OSError:
            pass

    if not exists_on_disk:
        status = "MISSING"
    elif latest is None:
        status = "UNCHECKED"
    elif latest["verified"]:
        status = "VERIFIED"
    elif latest["actual_sha256"] == "MISSING_FILE":
        status = "MISSING"
    else:
        status = "TAMPERED"

    return IntegrityStatusItem(
        evidence_id=row["id"],
        original_filename=row["original_filename"],
        file_type=row["file_type"],
        file_size_bytes=int(row["file_size_bytes"] or 0),
        expected_sha256=row["sha256_hash"],
        last_actual_sha256=latest["actual_sha256"] if latest else None,
        status=status,
        exists_on_disk=exists_on_disk,
        is_read_only=is_read_only,
        check_count=int(check_cnt),
        last_checked_at=latest["checked_at"] if latest else None,
        uploaded_at=row["uploaded_at"],
    )


@router.get("", response_model=IntegrityMonitorResponse)
def get_integrity_overview(case_id: str) -> IntegrityMonitorResponse:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        ev_rows = conn.execute(
            "SELECT * FROM evidence_files WHERE case_id = ? ORDER BY uploaded_at ASC",
            (case_id,),
        ).fetchall()
        items = [_build_file_status(conn, r) for r in ev_rows]
        total_checks = conn.execute(
            "SELECT COUNT(*) AS cnt FROM integrity_logs WHERE case_id = ?",
            (case_id,),
        ).fetchone()["cnt"]
        return IntegrityMonitorResponse(
            case_id=case_id,
            total_files=len(items),
            verified_count=sum(1 for i in items if i.status == "VERIFIED"),
            tampered_count=sum(1 for i in items if i.status == "TAMPERED"),
            missing_count=sum(1 for i in items if i.status == "MISSING"),
            unchecked_count=sum(1 for i in items if i.status == "UNCHECKED"),
            total_checks=int(total_checks),
            items=items,
        )


@router.post("/verify-all", response_model=IntegrityMonitorResponse)
def verify_all_evidence(case_id: str) -> IntegrityMonitorResponse:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        ev_rows = conn.execute(
            "SELECT * FROM evidence_files WHERE case_id = ? ORDER BY uploaded_at ASC",
            (case_id,),
        ).fetchall()
        now = utc_now_iso()
        ok_count = 0
        fail_count = 0
        for row in ev_rows:
            verified, actual = verify_file_integrity(Path(row["stored_path"]), row["sha256_hash"])
            conn.execute(
                """
                INSERT INTO integrity_logs (id, case_id, evidence_id, expected_sha256, actual_sha256, verified, checked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), case_id, row["id"], row["sha256_hash"], actual, int(verified), now),
            )
            if verified:
                ok_count += 1
            else:
                fail_count += 1
        log_custody(
            conn,
            case_id,
            "INTEGRITY_BATCH_SCAN",
            f"Batch SHA-256 integrity scan completed: {ok_count} verified, {fail_count} failed/missing.",
        )
        items = [_build_file_status(conn, r) for r in ev_rows]
        total_checks = conn.execute(
            "SELECT COUNT(*) AS cnt FROM integrity_logs WHERE case_id = ?",
            (case_id,),
        ).fetchone()["cnt"]
        return IntegrityMonitorResponse(
            case_id=case_id,
            total_files=len(items),
            verified_count=sum(1 for i in items if i.status == "VERIFIED"),
            tampered_count=sum(1 for i in items if i.status == "TAMPERED"),
            missing_count=sum(1 for i in items if i.status == "MISSING"),
            unchecked_count=sum(1 for i in items if i.status == "UNCHECKED"),
            total_checks=int(total_checks),
            items=items,
        )


@router.get("/history", response_model=list[IntegrityHistoryItem])
def get_integrity_history(
    case_id: str,
    evidence_id: str | None = Query(default=None),
    failed_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[IntegrityHistoryItem]:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")

        clauses = ["l.case_id = ?"]
        params: list[Any] = [case_id]
        if evidence_id:
            clauses.append("l.evidence_id = ?")
            params.append(evidence_id)
        if failed_only:
            clauses.append("l.verified = 0")
        params.append(limit)

        rows = conn.execute(
            f"""
            SELECT l.id, l.case_id, l.evidence_id, e.original_filename,
                   l.expected_sha256, l.actual_sha256, l.verified, l.checked_at
            FROM integrity_logs l
            JOIN evidence_files e ON e.id = l.evidence_id
            WHERE {' AND '.join(clauses)}
            ORDER BY l.checked_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
        return [
            IntegrityHistoryItem(
                id=r["id"],
                case_id=r["case_id"],
                evidence_id=r["evidence_id"],
                filename=r["original_filename"],
                expected_sha256=r["expected_sha256"],
                actual_sha256=r["actual_sha256"],
                verified=bool(r["verified"]),
                checked_at=r["checked_at"],
            )
            for r in rows
        ]
