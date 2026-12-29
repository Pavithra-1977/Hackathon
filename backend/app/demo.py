"""Restore the bundled synthetic demo case on hosts with temporary storage (Vercel).

Every serverless instance starts with an empty /tmp. Restoring the same snapshot gives
each instance the same case and evidence IDs, so requests work whichever one answers.
"""

import os
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from pathlib import Path

from app.config import DB_PATH, STORAGE_DIR, VAULT_DIR

SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "demo_snapshot.zip"


def is_temporary_storage() -> bool:
    return bool(os.getenv("VERCEL"))


def restore_demo_snapshot(snapshot: Path = SNAPSHOT_PATH) -> bool:
    """Unpack the snapshot unless a database already exists. Returns True if restored."""
    if DB_PATH.exists() or not snapshot.exists():
        return False

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=STORAGE_DIR))
    try:
        with zipfile.ZipFile(snapshot) as zf:
            zf.extractall(work)

        conn = sqlite3.connect(str(work / "demo.db"))
        try:
            rows = conn.execute("SELECT id, case_id, stored_filename FROM evidence_files").fetchall()
            for evidence_id, case_id, stored_filename in rows:
                target = VAULT_DIR / case_id / stored_filename
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(work / "vault" / case_id / stored_filename, target)
                    os.chmod(target, stat.S_IREAD)
                conn.execute(
                    "UPDATE evidence_files SET stored_path = ? WHERE id = ?", (str(target), evidence_id)
                )
            conn.commit()
        finally:
            conn.close()

        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        os.replace(work / "demo.db", DB_PATH)  # last step, so a half-restored state is never served
        return True
    finally:
        shutil.rmtree(work, ignore_errors=True)
