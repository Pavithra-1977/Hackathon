import hashlib
import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated temporary storage BEFORE importing app
_TMP_DIR = Path(tempfile.mkdtemp(prefix="forensiq_test_"))
os.environ["FORENSIQ_STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["FORENSIQ_DB_PATH"] = str(_TMP_DIR / "storage" / "test_forensiq.db")

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(ROOT_DIR / "sample_evidence"))

from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402
import generate_dataset  # noqa: E402


@pytest.fixture(scope="module")
def sample_files() -> list[Path]:
    out = _TMP_DIR / "dataset"
    out.mkdir(parents=True, exist_ok=True)
    return [
        generate_dataset.make_pdf(out),
        generate_dataset.make_docx(out),
        generate_dataset.make_csv(out),
        generate_dataset.make_json(out),
        *generate_dataset.make_logs_and_notes(out),
        *generate_dataset.make_images(out),
    ]


@pytest.fixture(scope="module")
def client() -> TestClient:
    init_db()
    with TestClient(app) as c:
        yield c


def test_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_full_forensiq_workflow(client: TestClient, sample_files: list[Path]):
    # 1. Create investigation case
    r_case = client.post(
        "/api/cases",
        json={
            "title": "Operation Meridian Test Case",
            "investigator": "Detective Elena Rostova",
            "description": "Automated end-to-end verification case.",
        },
    )
    assert r_case.status_code == 201, r_case.text
    case_id = r_case.json()["id"]

    # 2. Upload all multi-format synthetic evidence files
    files_payload = [
        ("files", (p.name, p.read_bytes(), "application/octet-stream"))
        for p in sample_files
    ]
    r_up = client.post(f"/api/cases/{case_id}/evidence/upload", files=files_payload)
    assert r_up.status_code == 201, r_up.text
    up = r_up.json()
    assert len(up["errors"]) == 0, f"Unexpected upload errors: {up['errors']}"
    assert len(up["uploaded"]) == len(sample_files)

    # 3. Verify SHA-256 preservation matches original bytes & verify endpoint passes
    ev_by_name = {e["original_filename"]: e for e in up["uploaded"]}
    for p in sample_files:
        expected_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        ev = ev_by_name[p.name]
        assert ev["sha256_hash"] == expected_sha
        assert ev["parse_status"] == "PARSED"
        assert ev["chunk_count"] >= 1

    pdf_ev = ev_by_name["incident_report.pdf"]
    assert pdf_ev["page_or_record_count"] == 3
    r_ver = client.post(f"/api/cases/{case_id}/evidence/{pdf_ev['id']}/verify")
    assert r_ver.status_code == 200
    assert r_ver.json()["verified"] is True

    # Verify image preview returns accurate image/* Content-Type even when uploaded as octet-stream
    img_ev = ev_by_name["workstation_screenshot_orig.png"]
    r_prev = client.get(f"/api/cases/{case_id}/evidence/{img_ev['id']}/preview")
    assert r_prev.status_code == 200
    assert r_prev.headers["content-type"] == "image/png"

    # Verify original download returns exact bytes untouched
    r_dl = client.get(f"/api/cases/{case_id}/evidence/{pdf_ev['id']}/download")
    assert r_dl.status_code == 200
    orig_pdf = next(p for p in sample_files if p.name == "incident_report.pdf")
    assert r_dl.content == orig_pdf.read_bytes()

    # 4. Verify FOR05 Duplicate & Near-Duplicate Detection
    r_dup = client.get(f"/api/cases/{case_id}/duplicates")
    assert r_dup.status_code == 200
    pairs = r_dup.json()

    exact_pairs = [p for p in pairs if p["duplicate_type"] == "EXACT_SHA256"]
    near_pairs = [p for p in pairs if p["duplicate_type"] == "NEAR_IMAGE_PHASH"]

    assert len(exact_pairs) == 1
    exact_names = {exact_pairs[0]["source_file"]["original_filename"], exact_pairs[0]["matched_file"]["original_filename"]}
    assert exact_names == {"firewall_syslog.log", "firewall_syslog_backup_copy.log"}

    assert len(near_pairs) >= 1
    # Ensure unrelated badge emblem is NOT falsely matched as near-duplicate
    for np in near_pairs:
        names = {np["source_file"]["original_filename"], np["matched_file"]["original_filename"]}
        assert "badge_emblem_unrelated.png" not in names, f"False positive near-duplicate: {names}"

    # 5. Verify Hybrid Search
    r_search = client.post(
        f"/api/cases/{case_id}/search",
        json={"query": "185.220.101.45 filesync-drop.cloud", "top_k": 5, "include_duplicates": False},
    )
    assert r_search.status_code == 200
    sh = r_search.json()
    assert sh["total_hits"] >= 2
    assert all(not h["is_exact_duplicate"] for h in sh["hits"])

    # 6. Verify FOR06 ForensicQuery Q&A with real validated citations
    r_ask = client.post(
        f"/api/cases/{case_id}/ask",
        json={"question": "What IP address received the suspicious data upload of 2.4 GB?", "top_k": 6},
    )
    assert r_ask.status_code == 200
    ans = r_ask.json()
    assert ans["sufficient_evidence"] is True
    assert ans["confidence_score"] > 0.25
    assert len(ans["citations"]) >= 1
    assert "185.220.101.45" in ans["answer"]
    for cit in ans["citations"]:
        assert cit["verified"] is True
        assert cit["source_filename"] in ev_by_name
        assert cit["reference_label"]

    # 7. Verify Insufficient-Evidence Guardrail (no hallucination!)
    r_insuff_topic = client.post(
        f"/api/cases/{case_id}/ask",
        json={"question": "What was the winning recipe for chocolate souffle in Paris 1984?"},
    )
    assert r_insuff_topic.status_code == 200
    ins = r_insuff_topic.json()
    assert ins["sufficient_evidence"] is False
    assert len(ins["citations"]) == 0
    assert "insufficient evidence" in ins["answer"].lower()

    r_insuff_ip = client.post(
        f"/api/cases/{case_id}/ask",
        json={"question": "Was there any upload to IP address 99.88.77.66?"},
    )
    assert r_insuff_ip.status_code == 200
    assert r_insuff_ip.json()["sufficient_evidence"] is False
    assert len(r_insuff_ip.json()["citations"]) == 0

    # 8. Verify NetworkX Correlation & Contradiction Detection
    r_corr = client.get(f"/api/cases/{case_id}/correlation")
    assert r_corr.status_code == 200
    corr = r_corr.json()
    assert len(corr["nodes"]) >= 5
    assert len(corr["edges"]) >= 5
    assert len(corr["contradictions"]) >= 1
    assert any("Marcus Vance" in c["entity"] for c in corr["contradictions"])

    # 9. Verify Chronological Timeline
    r_tl = client.get(f"/api/cases/{case_id}/timeline")
    assert r_tl.status_code == 200
    tl = r_tl.json()
    assert tl["total_events"] >= 8
    timestamps = [e["timestamp"] for e in tl["events"]]
    assert timestamps == sorted(timestamps), "Timeline events must be sorted chronologically"

    # 10. Verify Dashboard aggregates
    r_dash = client.get(f"/api/cases/{case_id}/dashboard")
    assert r_dash.status_code == 200
    dash = r_dash.json()
    assert dash["total_files"] == len(sample_files)
    assert dash["exact_duplicate_pairs"] == 1
    assert dash["near_duplicate_pairs"] >= 1
    assert dash["verified_files"] == 1
    assert dash["contradiction_count"] >= 1
    assert dash["timeline_event_count"] == tl["total_events"]
    assert len(dash["recent_custody_logs"]) >= 5
