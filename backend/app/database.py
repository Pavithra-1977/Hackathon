import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import DB_PATH


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    case_number TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    investigator TEXT DEFAULT 'Lead Investigator',
    status TEXT DEFAULT 'OPEN',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_files (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    file_ext TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256_hash TEXT NOT NULL,
    phash TEXT,
    dhash TEXT,
    image_width INTEGER,
    image_height INTEGER,
    page_or_record_count INTEGER DEFAULT 0,
    chunk_count INTEGER DEFAULT 0,
    parse_status TEXT NOT NULL DEFAULT 'PENDING',
    parse_error TEXT,
    metadata_json TEXT DEFAULT '{}',
    is_exact_duplicate INTEGER DEFAULT 0,
    duplicate_of_id TEXT,
    uploaded_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_evidence_case_id ON evidence_files(case_id);
CREATE INDEX IF NOT EXISTS idx_evidence_sha256 ON evidence_files(case_id, sha256_hash);

CREATE TABLE IF NOT EXISTS evidence_chunks (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    evidence_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    source_filename TEXT NOT NULL,
    reference_type TEXT NOT NULL,
    reference_label TEXT NOT NULL,
    page_number INTEGER,
    record_index INTEGER,
    content TEXT NOT NULL,
    timestamp_hint TEXT,
    metadata_json TEXT DEFAULT '{}',
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE,
    FOREIGN KEY (evidence_id) REFERENCES evidence_files(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chunks_case_id ON evidence_chunks(case_id);
CREATE INDEX IF NOT EXISTS idx_chunks_evidence_id ON evidence_chunks(evidence_id);

CREATE TABLE IF NOT EXISTS duplicate_pairs (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    source_evidence_id TEXT NOT NULL,
    matched_evidence_id TEXT NOT NULL,
    duplicate_type TEXT NOT NULL,
    similarity_score REAL NOT NULL,
    hamming_distance INTEGER,
    details TEXT DEFAULT '',
    detected_at TEXT NOT NULL,
    UNIQUE(case_id, source_evidence_id, matched_evidence_id, duplicate_type),
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE,
    FOREIGN KEY (source_evidence_id) REFERENCES evidence_files(id) ON DELETE CASCADE,
    FOREIGN KEY (matched_evidence_id) REFERENCES evidence_files(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_dup_case_id ON duplicate_pairs(case_id);

CREATE TABLE IF NOT EXISTS integrity_logs (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    evidence_id TEXT NOT NULL,
    expected_sha256 TEXT NOT NULL,
    actual_sha256 TEXT NOT NULL,
    verified INTEGER NOT NULL,
    checked_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE,
    FOREIGN KEY (evidence_id) REFERENCES evidence_files(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS query_history (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    sufficient_evidence INTEGER NOT NULL,
    confidence_score REAL NOT NULL,
    retrieval_mode TEXT NOT NULL,
    citations_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_query_case_id ON query_history(case_id);

CREATE TABLE IF NOT EXISTS chain_of_custody (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    evidence_id TEXT,
    action TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'System',
    details TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_custody_case_id ON chain_of_custody(case_id);

CREATE TABLE IF NOT EXISTS contradiction_reviews (
    contradiction_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'POSSIBLE_DISCREPANCY',
    reviewer_note TEXT DEFAULT '',
    reviewed_by TEXT DEFAULT 'Lead Investigator',
    reviewed_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_contra_rev_case_id ON contradiction_reviews(case_id);

CREATE TABLE IF NOT EXISTS investigator_notes (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT DEFAULT 'FINDING',
    author TEXT DEFAULT 'Lead Investigator',
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_notes_case_id ON investigator_notes(case_id);
"""


def get_db_path() -> Path:
    return DB_PATH


def init_db(db_path: Path | None = None) -> None:
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    target = db_path or get_db_path()
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
