import json
import mimetypes
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.config import ALLOWED_EXTENSIONS, MAX_UPLOAD_SIZE_BYTES
from app.database import get_connection
from app.schemas import ChunkResponse, EvidenceResponse, IntegrityCheckResponse, UploadSummaryResponse
from app.services.duplicates import detect_duplicates_for_case
from app.services.parser import classify_file_type, parse_evidence_file
from app.services.preservation import (
    log_custody,
    sanitize_filename,
    store_preserved_file,
    utc_now_iso,
    verify_file_integrity,
)

router = APIRouter(prefix="/api/cases/{case_id}/evidence", tags=["Evidence"])


def row_to_evidence(row: Any) -> EvidenceResponse:
    try:
        meta = json.loads(row["metadata_json"] or "{}")
    except json.JSONDecodeError:
        meta = {}
    return EvidenceResponse(
        id=row["id"],
        case_id=row["case_id"],
        original_filename=row["original_filename"],
        file_ext=row["file_ext"],
        mime_type=row["mime_type"],
        file_type=row["file_type"],
        file_size_bytes=row["file_size_bytes"],
        sha256_hash=row["sha256_hash"],
        phash=row["phash"],
        dhash=row["dhash"],
        image_width=row["image_width"],
        image_height=row["image_height"],
        page_or_record_count=row["page_or_record_count"] or 0,
        chunk_count=row["chunk_count"] or 0,
        parse_status=row["parse_status"],
        parse_error=row["parse_error"],
        metadata=meta,
        is_exact_duplicate=bool(row["is_exact_duplicate"]),
        duplicate_of_id=row["duplicate_of_id"],
        uploaded_at=row["uploaded_at"],
    )


@router.get("", response_model=list[EvidenceResponse])
def list_evidence(case_id: str, file_type: str | None = None) -> list[EvidenceResponse]:
    with get_connection() as conn:
        case_row = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="Case not found")
        if file_type:
            rows = conn.execute(
                "SELECT * FROM evidence_files WHERE case_id = ? AND file_type = ? ORDER BY uploaded_at DESC",
                (case_id, file_type.lower()),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM evidence_files WHERE case_id = ? ORDER BY uploaded_at DESC",
                (case_id,),
            ).fetchall()
        return [row_to_evidence(r) for r in rows]


@router.post("/upload", response_model=UploadSummaryResponse, status_code=status.HTTP_201_CREATED)
async def upload_evidence(case_id: str, files: list[UploadFile] = File(...)) -> UploadSummaryResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    with get_connection() as conn:
        case_row = conn.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="Case not found")

    uploaded_ids: list[str] = []
    errors: list[dict[str, str]] = []

    for uf in files:
        safe_name = sanitize_filename(uf.filename or "evidence")
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            errors.append(
                {
                    "filename": safe_name,
                    "error": f"Unsupported file format '{ext}'. Supported: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
                }
            )
            continue

        data = await uf.read()
        if len(data) == 0:
            errors.append({"filename": safe_name, "error": "Empty file (0 bytes)."})
            continue
        if len(data) > MAX_UPLOAD_SIZE_BYTES:
            errors.append(
                {
                    "filename": safe_name,
                    "error": f"File exceeds maximum allowed size ({MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB).",
                }
            )
            continue

        evidence_id = str(uuid.uuid4())
        guessed_mime = mimetypes.guess_type(safe_name)[0]
        if uf.content_type and uf.content_type != "application/octet-stream":
            mime_type = uf.content_type
        else:
            mime_type = guessed_mime or uf.content_type or "application/octet-stream"
        file_type = classify_file_type(ext)
        now = utc_now_iso()

        # Preserve original file immutably before any parsing
        try:
            stored_filename, stored_path, sha256_hash = store_preserved_file(
                case_id=case_id,
                evidence_id=evidence_id,
                original_filename=safe_name,
                data=data,
            )
        except Exception as exc:
            errors.append({"filename": safe_name, "error": f"Preservation failed: {exc}"})
            continue

        parse_status = "PARSED"
        parse_error = None
        page_or_record_count = 0
        phash = None
        dhash = None
        image_width = None
        image_height = None
        meta: dict[str, Any] = {}
        chunks = []

        try:
            result = parse_evidence_file(stored_path, ext, safe_name)
            file_type = result.file_type
            page_or_record_count = result.page_or_record_count
            chunks = result.chunks
            meta = result.metadata
            phash = result.phash
            dhash = result.dhash
            image_width = result.image_width
            image_height = result.image_height
        except Exception as exc:
            parse_status = "FAILED"
            parse_error = str(exc)

        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO evidence_files (
                    id, case_id, original_filename, stored_filename, stored_path,
                    file_ext, mime_type, file_type, file_size_bytes, sha256_hash,
                    phash, dhash, image_width, image_height, page_or_record_count,
                    chunk_count, parse_status, parse_error, metadata_json, uploaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id,
                    case_id,
                    safe_name,
                    stored_filename,
                    str(stored_path),
                    ext,
                    mime_type,
                    file_type,
                    len(data),
                    sha256_hash,
                    phash,
                    dhash,
                    image_width,
                    image_height,
                    page_or_record_count,
                    len(chunks),
                    parse_status,
                    parse_error,
                    json.dumps(meta, default=str),
                    now,
                ),
            )

            for c_idx, chunk in enumerate(chunks):
                conn.execute(
                    """
                    INSERT INTO evidence_chunks (
                        id, case_id, evidence_id, chunk_index, source_filename,
                        reference_type, reference_label, page_number, record_index,
                        content, timestamp_hint, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        case_id,
                        evidence_id,
                        c_idx,
                        safe_name,
                        chunk.reference_type,
                        chunk.reference_label,
                        chunk.page_number,
                        chunk.record_index,
                        chunk.content,
                        chunk.timestamp_hint,
                        json.dumps(chunk.metadata, default=str),
                    ),
                )

            log_custody(
                conn,
                case_id,
                "EVIDENCE_UPLOADED",
                f"Preserved '{safe_name}' ({len(data)} bytes) SHA-256={sha256_hash[:16]}... ({len(chunks)} chunks parsed).",
                evidence_id=evidence_id,
            )
            conn.execute("UPDATE cases SET updated_at = ? WHERE id = ?", (now, case_id))
            uploaded_ids.append(evidence_id)

    duplicates_detected = 0
    uploaded_records: list[EvidenceResponse] = []
    if uploaded_ids:
        with get_connection() as conn:
            dup_stats = detect_duplicates_for_case(conn, case_id)
            duplicates_detected = dup_stats["total"]
            for eid in uploaded_ids:
                row = conn.execute("SELECT * FROM evidence_files WHERE id = ?", (eid,)).fetchone()
                if row:
                    uploaded_records.append(row_to_evidence(row))

        # Invalidate cached retrieval index if retrieval module is initialized
        try:
            from app.services.retrieval import invalidate_case_index

            invalidate_case_index(case_id)
        except Exception:
            pass

    return UploadSummaryResponse(
        uploaded=uploaded_records,
        duplicates_detected=duplicates_detected,
        errors=errors,
    )


@router.get("/{evidence_id}", response_model=EvidenceResponse)
def get_evidence(case_id: str, evidence_id: str) -> EvidenceResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM evidence_files WHERE id = ? AND case_id = ?",
            (evidence_id, case_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Evidence file not found")
        return row_to_evidence(row)


@router.get("/{evidence_id}/chunks", response_model=list[ChunkResponse])
def get_evidence_chunks(case_id: str, evidence_id: str) -> list[ChunkResponse]:
    with get_connection() as conn:
        exists = conn.execute(
            "SELECT id FROM evidence_files WHERE id = ? AND case_id = ?",
            (evidence_id, case_id),
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Evidence file not found")
        rows = conn.execute(
            "SELECT * FROM evidence_chunks WHERE case_id = ? AND evidence_id = ? ORDER BY chunk_index ASC",
            (case_id, evidence_id),
        ).fetchall()
        out: list[ChunkResponse] = []
        for r in rows:
            try:
                meta = json.loads(r["metadata_json"] or "{}")
            except json.JSONDecodeError:
                meta = {}
            out.append(
                ChunkResponse(
                    id=r["id"],
                    case_id=r["case_id"],
                    evidence_id=r["evidence_id"],
                    chunk_index=r["chunk_index"],
                    source_filename=r["source_filename"],
                    reference_type=r["reference_type"],
                    reference_label=r["reference_label"],
                    page_number=r["page_number"],
                    record_index=r["record_index"],
                    content=r["content"],
                    timestamp_hint=r["timestamp_hint"],
                    metadata=meta,
                )
            )
        return out


@router.post("/{evidence_id}/verify", response_model=IntegrityCheckResponse)
def verify_evidence(case_id: str, evidence_id: str) -> IntegrityCheckResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM evidence_files WHERE id = ? AND case_id = ?",
            (evidence_id, case_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Evidence file not found")
        verified, actual = verify_file_integrity(Path(row["stored_path"]), row["sha256_hash"])
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO integrity_logs (id, case_id, evidence_id, expected_sha256, actual_sha256, verified, checked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), case_id, evidence_id, row["sha256_hash"], actual, int(verified), now),
        )
        log_custody(
            conn,
            case_id,
            "INTEGRITY_VERIFIED" if verified else "INTEGRITY_FAILED",
            f"SHA-256 check on '{row['original_filename']}': {'MATCH' if verified else 'MISMATCH'}.",
            evidence_id=evidence_id,
        )
        return IntegrityCheckResponse(
            evidence_id=evidence_id,
            filename=row["original_filename"],
            expected_sha256=row["sha256_hash"],
            actual_sha256=actual,
            verified=verified,
            checked_at=now,
            message="Integrity verified: preserved file matches original SHA-256 digest."
            if verified
            else "Integrity alert: preserved file digest does NOT match original SHA-256!",
        )


@router.get("/{evidence_id}/download")
def download_original_evidence(case_id: str, evidence_id: str) -> FileResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT original_filename, stored_path, mime_type FROM evidence_files WHERE id = ? AND case_id = ?",
            (evidence_id, case_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Evidence file not found")
        stored_path = Path(row["stored_path"])
        if not stored_path.exists():
            raise HTTPException(status_code=404, detail="Preserved evidence file missing from vault")
        return FileResponse(
            path=str(stored_path),
            filename=row["original_filename"],
            media_type=row["mime_type"],
        )


@router.get("/{evidence_id}/preview")
def preview_evidence_file(case_id: str, evidence_id: str) -> FileResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT original_filename, stored_path, mime_type FROM evidence_files WHERE id = ? AND case_id = ?",
            (evidence_id, case_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Evidence file not found")
        stored_path = Path(row["stored_path"])
        if not stored_path.exists():
            raise HTTPException(status_code=404, detail="Preserved evidence file missing from vault")
        media_type = row["mime_type"]
        if not media_type or media_type == "application/octet-stream":
            media_type = mimetypes.guess_type(row["original_filename"])[0] or "application/octet-stream"
        return FileResponse(
            path=str(stored_path),
            media_type=media_type,
            headers={"Content-Disposition": f'inline; filename="{row["original_filename"]}"'},
        )
