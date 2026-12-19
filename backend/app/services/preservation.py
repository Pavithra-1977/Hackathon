import hashlib
import os
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import VAULT_DIR


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def sanitize_filename(filename: str) -> str:
    base = Path(filename.replace("\\", "/")).name.strip()
    if not base or base in {".", ".."}:
        return "unnamed_evidence"
    # Strip control characters while keeping readable unicode/punctuation
    cleaned = "".join(ch for ch in base if ord(ch) >= 32 and ch not in '<>:"|?*')
    return cleaned or "unnamed_evidence"


def store_preserved_file(
    case_id: str,
    evidence_id: str,
    original_filename: str,
    data: bytes,
) -> tuple[str, Path, str]:
    """
    Persist original evidence bytes into an immutable per-case vault directory.
    Returns (stored_filename, stored_path, sha256_hash).
    Never overwrites existing files and marks preserved files read-only.
    """
    sha256_hash = compute_sha256_bytes(data)
    safe_name = sanitize_filename(original_filename)
    ext = Path(safe_name).suffix.lower()

    case_vault = VAULT_DIR / case_id
    case_vault.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{evidence_id}_{sha256_hash[:12]}{ext}"
    stored_path = case_vault / stored_filename

    if stored_path.exists():
        raise FileExistsError(f"Preserved evidence path already exists: {stored_filename}")

    with stored_path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())

    # Mark file read-only to prevent accidental modification
    try:
        os.chmod(stored_path, stat.S_IREAD)
    except OSError:
        pass

    return stored_filename, stored_path, sha256_hash


def verify_file_integrity(stored_path: Path, expected_sha256: str) -> tuple[bool, str]:
    if not stored_path.exists():
        return False, "MISSING_FILE"
    actual = compute_sha256_file(stored_path)
    return (actual.lower() == expected_sha256.lower()), actual


def log_custody(
    conn: Any,
    case_id: str,
    action: str,
    details: str = "",
    evidence_id: str | None = None,
    actor: str = "FORENSIQ System",
) -> None:
    conn.execute(
        """
        INSERT INTO chain_of_custody (id, case_id, evidence_id, action, actor, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (str(uuid.uuid4()), case_id, evidence_id, action, actor, details, utc_now_iso()),
    )
