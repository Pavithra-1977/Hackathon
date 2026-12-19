import os
import stat
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_TMP_DIR = Path(tempfile.mkdtemp(prefix="forensiq_edge_"))
os.environ["FORENSIQ_STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["FORENSIQ_DB_PATH"] = str(_TMP_DIR / "storage" / "edge.db")

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import get_connection, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client() -> TestClient:
    init_db()
    with TestClient(app) as c:
        yield c


def test_upload_validation_and_sanitization(client: TestClient):
    case = client.post("/api/cases", json={"title": "Security Validation Case"}).json()
    cid = case["id"]

    # Unsupported extension & empty file must be rejected cleanly
    r = client.post(
        f"/api/cases/{cid}/evidence/upload",
        files=[
            ("files", ("malware.exe", b"MZtest", "application/octet-stream")),
            ("files", ("empty.txt", b"", "text/plain")),
            ("files", ("../../traversal_note.txt", b"2026-11-10T10:00:00Z Safe preserved note.", "text/plain")),
        ],
    )
    assert r.status_code == 201
    body = r.json()
    assert len(body["errors"]) == 2
    assert len(body["uploaded"]) == 1
    assert body["uploaded"][0]["original_filename"] == "traversal_note.txt"


def test_tamper_detection_triggers_alert(client: TestClient):
    case = client.post("/api/cases", json={"title": "Tamper Detection Case"}).json()
    cid = case["id"]

    r = client.post(
        f"/api/cases/{cid}/evidence/upload",
        files=[("files", ("audit.txt", b"Original unmodified evidence bytes.", "text/plain"))],
    )
    ev_id = r.json()["uploaded"][0]["id"]

    # First verify passes
    v1 = client.post(f"/api/cases/{cid}/evidence/{ev_id}/verify").json()
    assert v1["verified"] is True

    # Simulate external disk tampering on the isolated test copy only
    with get_connection() as conn:
        stored_path = Path(
            conn.execute("SELECT stored_path FROM evidence_files WHERE id = ?", (ev_id,)).fetchone()["stored_path"]
        )
    os.chmod(stored_path, stat.S_IWRITE | stat.S_IREAD)
    stored_path.write_bytes(b"TAMPERED evidence bytes!")

    v2 = client.post(f"/api/cases/{cid}/evidence/{ev_id}/verify").json()
    assert v2["verified"] is False
    assert v2["actual_sha256"] != v2["expected_sha256"]
    assert "does not match" in v2["message"].lower()


def test_empty_case_graceful_responses(client: TestClient):
    case = client.post("/api/cases", json={"title": "Empty Case"}).json()
    cid = case["id"]

    assert client.get(f"/api/cases/{cid}/evidence").json() == []
    assert client.get(f"/api/cases/{cid}/duplicates").json() == []
    assert client.get(f"/api/cases/{cid}/timeline").json()["total_events"] == 0
    assert client.get(f"/api/cases/{cid}/correlation").json()["nodes"] == []

    ask = client.post(f"/api/cases/{cid}/ask", json={"question": "Who uploaded the data?"}).json()
    assert ask["sufficient_evidence"] is False
    assert ask["citations"] == []
