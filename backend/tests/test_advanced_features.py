import io
import os
import stat
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

_TMP_DIR = Path(tempfile.mkdtemp(prefix="forensiq_adv_"))
os.environ["FORENSIQ_STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["FORENSIQ_DB_PATH"] = str(_TMP_DIR / "storage" / "adv.db")

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import get_connection, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client() -> TestClient:
    init_db()
    with TestClient(app) as c:
        yield c


def test_integrity_monitor_batch_history_and_tamper(client: TestClient):
    cid = client.post("/api/cases", json={"title": "Integrity Monitor Case"}).json()["id"]
    up = client.post(
        f"/api/cases/{cid}/evidence/upload",
        files=[
            ("files", ("file_a.txt", b"2026-11-14T10:00:00Z User Alice Smith logged in.", "text/plain")),
            ("files", ("file_b.txt", b"2026-11-14T11:00:00Z User Bob Jones logged in.", "text/plain")),
        ],
    ).json()
    ev_a, ev_b = up["uploaded"][0], up["uploaded"][1]

    # Initially unchecked
    mon0 = client.get(f"/api/cases/{cid}/integrity").json()
    assert mon0["total_files"] == 2
    assert mon0["unchecked_count"] == 2

    # Batch verify all
    mon1 = client.post(f"/api/cases/{cid}/integrity/verify-all").json()
    assert mon1["verified_count"] == 2
    assert mon1["tampered_count"] == 0
    assert mon1["total_checks"] == 2

    # Simulate external disk tamper on file_b only in isolated temp vault
    with get_connection() as conn:
        sp = Path(conn.execute("SELECT stored_path FROM evidence_files WHERE id = ?", (ev_b["id"],)).fetchone()["stored_path"])
    os.chmod(sp, stat.S_IWRITE | stat.S_IREAD)
    sp.write_bytes(b"MODIFIED BY TEST")

    mon2 = client.post(f"/api/cases/{cid}/integrity/verify-all").json()
    assert mon2["verified_count"] == 1
    assert mon2["tampered_count"] == 1

    hist_fail = client.get(f"/api/cases/{cid}/integrity/history?failed_only=true").json()
    assert len(hist_fail) == 1
    assert hist_fail[0]["filename"] == "file_b.txt"
    assert hist_fail[0]["verified"] is False

    hist_a = client.get(f"/api/cases/{cid}/integrity/history?evidence_id={ev_a['id']}").json()
    assert len(hist_a) == 2
    assert all(h["verified"] is True for h in hist_a)

    dash = client.get(f"/api/cases/{cid}/dashboard").json()
    assert dash["tampered_files"] == 1


def test_timeline_timezone_normalization_and_filters(client: TestClient):
    cid1 = client.post("/api/cases", json={"title": "TZ Case Alpha"}).json()["id"]
    cid2 = client.post("/api/cases", json={"title": "TZ Case Beta"}).json()["id"]

    # 2026-11-14T23:30:00+05:30 IST == 2026-11-14T18:00:00Z UTC
    log_ist = b"2026-11-14T23:30:00+05:30 INFO host=WKSTN-01 msg=Uploaded archive Q4.zip\n"
    log_utc = b"2026-11-14T19:00:00Z INFO host=WKSTN-01 msg=Connected USB-7788 drive\n"
    client.post(
        f"/api/cases/{cid1}/evidence/upload",
        files=[
            ("files", ("ist_events.log", log_ist, "text/plain")),
            ("files", ("ist_events_dup.log", log_ist, "text/plain")),  # exact dup excluded
            ("files", ("utc_events.log", log_utc, "text/plain")),
        ],
    )
    client.post(
        f"/api/cases/{cid2}/evidence/upload",
        files=[("files", ("beta_event.log", b"2026-11-15T08:00:00Z INFO msg=VPN login\n", "text/plain"))],
    )

    tl = client.get(f"/api/cases/{cid1}/timeline").json()
    assert tl["total_events"] == 2  # duplicate excluded
    first, second = tl["events"][0], tl["events"][1]
    assert first["normalized_utc"] == "2026-11-14T18:00:00Z"
    assert first["original_timestamp"] == "2026-11-14T23:30:00+05:30"
    assert first["timezone_assumed"] is False
    assert "05:30" in first["original_timezone"]
    assert second["normalized_utc"] == "2026-11-14T19:00:00Z"

    # Source filter
    tl_src = client.get(f"/api/cases/{cid1}/timeline?source_filename=utc_events.log").json()
    assert tl_src["total_events"] == 1
    assert tl_src["events"][0]["source_filename"] == "utc_events.log"

    # Time range filter
    tl_rng = client.get(
        f"/api/cases/{cid1}/timeline?start_time=2026-11-14T18:30:00Z&end_time=2026-11-14T20:00:00Z"
    ).json()
    assert tl_rng["total_events"] == 1
    assert tl_rng["events"][0]["source_filename"] == "utc_events.log"

    # Cross-case timeline
    tl_all = client.get("/api/timeline?start_time=2026-11-14T00:00:00Z&end_time=2026-11-16T00:00:00Z").json()
    assert tl_all["total_events"] >= 3
    case_ids_seen = {e["case_id"] for e in tl_all["events"]}
    assert cid1 in case_ids_seen and cid2 in case_ids_seen


def test_graph_files_contradiction_review_and_pdf_report(client: TestClient):
    case = client.post("/api/cases", json={"title": "Report & Conflict Verification"}).json()
    cid = case["id"]

    # Contradicting alibi vs log + identity conflict on WKSTN-90 + duplicate excluded
    stmt = (
        b"2026-11-14 On 2026-11-14, Alice Mercer claimed she left the office at 17:00 "
        b"and denied accessing WKSTN-90 or 185.100.200.5.\n"
    )
    log_a = b"2026-11-14T22:15:00Z user: Alice Mercer | BADGE_ENTRY Server Room | host=WKSTN-90 | dst=185.100.200.5\n"
    log_b = b"2026-11-14T22:20:00Z user: Victor Hayes | host=WKSTN-90 | action=LOGIN\n"
    client.post(
        f"/api/cases/{cid}/evidence/upload",
        files=[
            ("files", ("alice_statement.txt", stmt, "text/plain")),
            ("files", ("badge_log.log", log_a, "text/plain")),
            ("files", ("badge_log_copy.log", log_a, "text/plain")),  # exact dup
            ("files", ("iam_login.log", log_b, "text/plain")),
        ],
    )

    corr = client.get(f"/api/cases/{cid}/correlation").json()
    file_nodes = [n for n in corr["nodes"] if n["type"] == "file"]
    file_labels = {n["label"] for n in file_nodes}
    assert "badge_log.log" in file_labels
    assert "badge_log_copy.log" not in file_labels  # duplicate excluded from graph

    assert all("evidence_sources" in e and len(e["evidence_sources"]) >= 1 for e in corr["edges"])
    assert len(corr["contradictions"]) >= 2
    cats = {c["category"] for c in corr["contradictions"]}
    assert "TIMESTAMP_ALIBI_CONFLICT" in cats or "STATEMENT_VS_LOG_CONFLICT" in cats
    assert "IDENTITY_CONFLICT" in cats

    # Default review status is POSSIBLE_DISCREPANCY with explanation
    target_c = corr["contradictions"][0]
    assert target_c["review_status"] == "POSSIBLE_DISCREPANCY"
    assert target_c["detection_origin"] == "AI_RULE_ANALYSIS"
    assert len(target_c["explanation"]) > 15

    # Confirm contradiction via review endpoint
    rev = client.post(
        f"/api/cases/{cid}/contradictions/{target_c['id']}/review",
        json={
            "review_status": "CONFIRMED_CONTRADICTION",
            "reviewer_note": "Cross-checked CCTV frame confirming badge entry.",
            "reviewed_by": "Inspector Rao",
        },
    )
    assert rev.status_code == 200

    # Reload correlation and verify persisted status
    corr2 = client.get(f"/api/cases/{cid}/correlation").json()
    matched = next(c for c in corr2["contradictions"] if c["id"] == target_c["id"])
    assert matched["review_status"] == "CONFIRMED_CONTRADICTION"
    assert matched["reviewed_by"] == "Inspector Rao"

    # Add investigator note
    note = client.post(
        f"/api/cases/{cid}/notes",
        json={
            "title": "Confirmed CCTV Match",
            "content": "CCTV footage aligns with 22:15 badge entry.",
            "category": "FINDING",
            "author": "Inspector Rao",
        },
    )
    assert note.status_code == 201
    notes = client.get(f"/api/cases/{cid}/notes").json()
    assert len(notes) == 1

    # Generate PDF report and validate actual PDF structure & separated sections
    pdf_resp = client.get(f"/api/cases/{cid}/report/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    reader = PdfReader(io.BytesIO(pdf_resp.content))
    full_text = "\n".join((p.extract_text() or "") for p in reader.pages)
    assert case["case_number"] in full_text
    assert "INVESTIGATOR-CONFIRMED" in full_text
    assert "AI-GENERATED / UNCONFIRMED" in full_text
    assert "Confirmed CCTV Match" in full_text
    assert "badge_log_copy.log" in full_text  # appears in dup group / inventory

    # Confirm custody log recorded review, note, and PDF report generation
    custody = client.get(f"/api/cases/{cid}/custody").json()
    actions = {item["action"] for item in custody}
    assert "CONTRADICTION_REVIEWED" in actions
    assert "INVESTIGATOR_NOTE_ADDED" in actions
    assert "REPORT_GENERATED" in actions

    # Cleanup note delete works
    del_resp = client.delete(f"/api/cases/{cid}/notes/{notes[0]['id']}")
    assert del_resp.status_code == 200
