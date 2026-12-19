from fastapi import APIRouter, HTTPException, Query

from app.config import PHASH_NEAR_DUPLICATE_THRESHOLD
from app.database import get_connection
from app.routers.evidence import row_to_evidence
from app.schemas import DuplicatePairResponse
from app.services.duplicates import detect_duplicates_for_case

router = APIRouter(prefix="/api/cases/{case_id}/duplicates", tags=["Duplicates"])


@router.get("", response_model=list[DuplicatePairResponse])
def list_duplicates(case_id: str) -> list[DuplicatePairResponse]:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        pairs = conn.execute(
            """
            SELECT * FROM duplicate_pairs
            WHERE case_id = ?
            ORDER BY
                CASE duplicate_type WHEN 'EXACT_SHA256' THEN 0 ELSE 1 END,
                similarity_score DESC
            """,
            (case_id,),
        ).fetchall()

        results: list[DuplicatePairResponse] = []
        for p in pairs:
            src = conn.execute("SELECT * FROM evidence_files WHERE id = ?", (p["source_evidence_id"],)).fetchone()
            mtc = conn.execute("SELECT * FROM evidence_files WHERE id = ?", (p["matched_evidence_id"],)).fetchone()
            if not src or not mtc:
                continue
            results.append(
                DuplicatePairResponse(
                    id=p["id"],
                    case_id=p["case_id"],
                    duplicate_type=p["duplicate_type"],
                    similarity_score=p["similarity_score"],
                    hamming_distance=p["hamming_distance"],
                    details=p["details"] or "",
                    detected_at=p["detected_at"],
                    source_file=row_to_evidence(src),
                    matched_file=row_to_evidence(mtc),
                )
            )
        return results


@router.post("/rescan")
def rescan_duplicates(
    case_id: str,
    phash_threshold: int = Query(default=PHASH_NEAR_DUPLICATE_THRESHOLD, ge=1, le=24),
) -> dict[str, int]:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        return detect_duplicates_for_case(conn, case_id, phash_threshold=phash_threshold)
