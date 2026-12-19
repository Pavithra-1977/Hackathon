import json

from fastapi import APIRouter, HTTPException

from app.database import get_connection
from app.schemas import (
    AskRequest,
    AskResponse,
    Citation,
    QueryHistoryItem,
    SearchHit,
    SearchRequest,
    SearchResponse,
)
from app.services.qa import answer_question
from app.services.retrieval import get_or_build_case_index

router = APIRouter(prefix="/api/cases/{case_id}", tags=["ForensicQuery & Search"])


@router.post("/search", response_model=SearchResponse)
def search_evidence(case_id: str, payload: SearchRequest) -> SearchResponse:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        index = get_or_build_case_index(conn, case_id)
        mode, raw_hits = index.search(
            query=payload.query,
            top_k=payload.top_k,
            file_types=payload.file_types,
            include_duplicates=payload.include_duplicates,
        )
        hits = [
            SearchHit(
                chunk_id=h["chunk_id"],
                evidence_id=h["evidence_id"],
                source_filename=h["source_filename"],
                file_type=h["file_type"],
                reference_type=h["reference_type"],
                reference_label=h["reference_label"],
                page_number=h["page_number"],
                record_index=h["record_index"],
                content=h["content"],
                timestamp_hint=h["timestamp_hint"],
                score=h["score"],
                bm25_score=h["bm25_score"],
                semantic_score=h["semantic_score"],
                is_exact_duplicate=h["is_exact_duplicate"],
            )
            for h in raw_hits
        ]
        return SearchResponse(
            query=payload.query,
            retrieval_mode=mode,
            total_hits=len(hits),
            hits=hits,
        )


@router.post("/ask", response_model=AskResponse)
def ask_forensic_question(case_id: str, payload: AskRequest) -> AskResponse:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        return answer_question(
            conn=conn,
            case_id=case_id,
            question=payload.question,
            top_k=payload.top_k,
            include_duplicates=payload.include_duplicates,
        )


@router.get("/queries", response_model=list[QueryHistoryItem])
def get_query_history(case_id: str, limit: int = 30) -> list[QueryHistoryItem]:
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Case not found")
        rows = conn.execute(
            """
            SELECT * FROM query_history
            WHERE case_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (case_id, min(max(limit, 1), 100)),
        ).fetchall()
        out: list[QueryHistoryItem] = []
        for r in rows:
            try:
                raw_cits = json.loads(r["citations_json"] or "[]")
                cits = [Citation(**c) for c in raw_cits]
            except Exception:
                cits = []
            out.append(
                QueryHistoryItem(
                    id=r["id"],
                    case_id=r["case_id"],
                    question=r["question"],
                    answer=r["answer"],
                    sufficient_evidence=bool(r["sufficient_evidence"]),
                    confidence_score=r["confidence_score"],
                    retrieval_mode=r["retrieval_mode"],
                    citations=cits,
                    created_at=r["created_at"],
                )
            )
        return out
