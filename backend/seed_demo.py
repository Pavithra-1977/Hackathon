"""Seed the Operation Meridian synthetic demo case into the FORENSIQ SQLite database."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


def main() -> None:
    init_db()
    gen_dir = ROOT_DIR / "sample_evidence" / "generated"
    if not gen_dir.exists() or not any(gen_dir.iterdir()):
        print("Generated dataset missing. Run sample_evidence/generate_dataset.py first.")
        sys.exit(1)

    files = sorted(p for p in gen_dir.iterdir() if p.is_file())
    with TestClient(app) as client:
        existing = client.get("/api/cases").json()
        target = next((c for c in existing if c["case_number"] == "FRQ-2026-001"), None)
        if target:
            cid = target["id"]
            print(f"Using existing case {target['case_number']} ({cid})")
        else:
            c = client.post(
                "/api/cases",
                json={
                    "case_number": "FRQ-2026-001",
                    "title": "Operation Meridian — Insider Data Exfiltration",
                    "investigator": "Detective Elena Rostova",
                    "description": (
                        "Suspected after-hours exfiltration of 2.4 GB Q4_Mergers_Backup.7z from "
                        "WKSTN-FIN-04 to external cloud storage via removable media and HTTPS upload."
                    ),
                },
            ).json()
            cid = c["id"]
            payload = [("files", (p.name, p.read_bytes(), "application/octet-stream")) for p in files]
            up = client.post(f"/api/cases/{cid}/evidence/upload", files=payload).json()
            print(f"Seeded {len(up['uploaded'])} files | errors={up['errors']}")
            pdf = next(e for e in up["uploaded"] if e["original_filename"] == "incident_report.pdf")
            client.post(f"/api/cases/{cid}/evidence/{pdf['id']}/verify")

        dups = client.get(f"/api/cases/{cid}/duplicates").json()
        print(f"\n--- DUPLICATES ({len(dups)}) ---")
        for d in dups:
            print(
                f"  [{d['duplicate_type']}] {d['source_file']['original_filename']} <-> "
                f"{d['matched_file']['original_filename']} | sim={d['similarity_score']} dist={d['hamming_distance']}"
            )

        corr = client.get(f"/api/cases/{cid}/correlation").json()
        print("\n--- CORRELATION ---")
        print("  Stats:", corr["stats"])
        print("  Entity summary:", corr["entity_summary"])
        print(f"  Contradictions ({len(corr['contradictions'])}):")
        for x in corr["contradictions"]:
            print(f"    [{x['severity']}] {x['category']} | {x['summary']}")

        tl = client.get(f"/api/cases/{cid}/timeline").json()
        print(f"\n--- TIMELINE ({tl['total_events']} events) ---")
        for e in tl["events"][:6]:
            print(f"  {e['timestamp']} [{e['category']}] {e['source_filename']} ({e['reference_label']})")

        for q in [
            "What IP address received the suspicious data upload?",
            "Who connected a USB device and when did it happen?",
            "Was there any transaction involving Bitcoin wallet 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa?",
        ]:
            ans = client.post(f"/api/cases/{cid}/ask", json={"question": q, "top_k": 5}).json()
            print(f"\n--- ASK: {q} ---")
            print(
                f"  sufficient={ans['sufficient_evidence']} conf={ans['confidence_score']} "
                f"mode={ans['retrieval_mode']} cits={len(ans['citations'])}"
            )
            print("  " + ans["answer"][:300].replace("\n", " "))


if __name__ == "__main__":
    main()
