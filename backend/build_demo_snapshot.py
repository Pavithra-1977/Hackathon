"""Rebuild demo_snapshot.zip from sample_evidence/generated (synthetic data only)."""

import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
OUTPUT = BACKEND_DIR / "demo_snapshot.zip"

_TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
STORAGE = Path(_TMP.name) / "storage"
os.environ["FORENSIQ_STORAGE_DIR"] = str(STORAGE)
os.environ["FORENSIQ_DB_PATH"] = str(STORAGE / "forensiq.db")

import seed_demo  # noqa: E402  (must follow the environment setup above)


def main() -> None:
    seed_demo.main()
    db = STORAGE / "demo.db"
    conn = sqlite3.connect(str(STORAGE / "forensiq.db"))
    conn.execute("DELETE FROM query_history")
    conn.execute("UPDATE evidence_files SET stored_path = stored_filename")
    conn.commit()
    conn.execute("VACUUM INTO ?", (str(db),))
    conn.close()
    with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(db, "demo.db")
        for path in sorted((STORAGE / "vault").rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(STORAGE).as_posix())
    print(f"\nWrote {OUTPUT.name} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
