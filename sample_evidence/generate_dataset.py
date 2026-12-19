"""
Synthetic Forensic Dataset Generator for FORENSIQ (Operation Meridian).

Generates realistic multi-format evidence files for testing:
- FOR05: Exact SHA-256 duplicate + near-duplicate resized/recompressed/annotated images
- FOR06: Cross-file evidence Q&A with page/record citations & contradiction detection
"""

from pathlib import Path
import csv
import json
import shutil

from docx import Document
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

OUT_DIR = Path(__file__).resolve().parent / "generated"


def make_pdf(out_dir: Path) -> Path:
    path = out_dir / "incident_report.pdf"
    c = canvas.Canvas(str(path), pagesize=letter)
    w, h = letter

    # Page 1
    c.setFont("Helvetica-Bold", 16)
    c.drawString(54, h - 60, "FORENSIQ Case File — Operation Meridian")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(54, h - 85, "Page 1: Executive Summary & Incident Trigger")
    c.setFont("Helvetica", 10.5)
    lines_p1 = [
        "Case Reference: FRQ-2026-001 | Classification: Confidential Internal Investigation",
        "Date Opened: 2026-11-15 | Lead Investigator: Detective Elena Rostova (elena.rostova@meridian.local)",
        "",
        "On 2026-11-14 at 22:45:00 UTC, Meridian Corp SIEM raised a CRITICAL data exfiltration alert",
        "originating from workstation WKSTN-FIN-04 assigned to Senior Analyst Marcus Vance",
        "(marcus.vance@meridian.local). An encrypted archive named Q4_Mergers_Backup.7z (2.4 GB)",
        "was transmitted over HTTPS port 443 to external IP address 185.220.101.45 hosting the",
        "unapproved cloud storage domain filesync-drop.cloud.",
        "",
        "Internal audit records confirm that Meridian Finance policy strictly prohibits personal",
        "removable storage devices and external cloud uploads outside approved backup windows.",
        "This report consolidates network telemetry, physical badge logs, USB device artifacts,",
        "and witness interview statements preserved for forensic review.",
    ]
    y = h - 115
    for ln in lines_p1:
        c.drawString(54, y, ln)
        y -= 16
    c.showPage()

    # Page 2
    c.setFont("Helvetica-Bold", 12)
    c.drawString(54, h - 60, "Page 2: Forensic Host & Removable Media Artifacts")
    c.setFont("Helvetica", 10.5)
    lines_p2 = [
        "Host Examined: WKSTN-FIN-04 | Internal IP: 10.20.4.18",
        "At 2026-11-14 22:18:05 UTC, Windows USBSTOR logs recorded mounting of removable drive",
        "USB-9942-XK (Kingston DataTraveler 128GB). Files from \\\\FIN-SRV-01\\Mergers\\2026\\",
        "were copied to the removable volume between 22:19:10 and 22:26:40 UTC.",
        "",
        "Immediately after staging the archive locally, the user session authenticated via",
        "account marcus.vance@meridian.local initiated an outbound transfer of 2.4 GB to",
        "destination IP 185.220.101.45 (filesync-drop.cloud). Transfer terminated at 22:41:22 UTC.",
        "",
        "A second login attempt from remote IP 198.51.100.77 targeting account david.chen@meridian.local",
        "was blocked by MFA policy at 2026-11-14 23:02:11 UTC.",
    ]
    y = h - 92
    for ln in lines_p2:
        c.drawString(54, y, ln)
        y -= 16
    c.showPage()

    # Page 3
    c.setFont("Helvetica-Bold", 12)
    c.drawString(54, h - 60, "Page 3: Preservation Summary & Next Steps")
    c.setFont("Helvetica", 10.5)
    lines_p3 = [
        "All collected log exports, workstation screenshots, and interview transcripts have been",
        "hashed using SHA-256 and placed into the immutable FORENSIQ evidence vault.",
        "Review of Marcus Vance's signed statement (witness_statement_marcus.docx) is required",
        "due to apparent discrepancies with physical badge entry and USB mount timestamps.",
        "",
        "Recommended Actions:",
        "1. Preserve external ISP logs relating to 185.220.101.45 and filesync-drop.cloud.",
        "2. Recover physical Kingston USB device USB-9942-XK.",
        "3. Conduct follow-up interview with Marcus Vance regarding 2026-11-14 after-hours access.",
    ]
    y = h - 92
    for ln in lines_p3:
        c.drawString(54, y, ln)
        y -= 16
    c.save()
    return path


def make_docx(out_dir: Path) -> Path:
    path = out_dir / "witness_statement_marcus.docx"
    doc = Document()
    doc.add_heading("Witness Interview Statement — Marcus Vance", level=1)
    doc.add_paragraph(
        "Interview Date: 2026-11-15 | Interviewer: Detective Elena Rostova | Subject: Marcus Vance (marcus.vance@meridian.local)"
    )
    doc.add_paragraph(
        "Statement Summary: On 2026-11-14, Marcus Vance stated that he left the office at 18:00 and went home. "
        "He denied entering the building or server room later that evening and claimed he was offline after 18:30."
    )
    doc.add_paragraph(
        "Regarding removable storage: On 2026-11-14, Marcus Vance denied ever owning or connecting a USB device "
        "such as USB-9942-XK to workstation WKSTN-FIN-04. He also claimed he had never heard of filesync-drop.cloud "
        "or destination IP 185.220.101.45."
    )
    doc.add_paragraph(
        "Co-worker Note: David Chen (david.chen@meridian.local) confirmed he worked remotely from home on "
        "2026-11-14 and received an unexpected MFA prompt around 23:02 UTC."
    )

    tbl = doc.add_table(rows=4, cols=3)
    headers = ["Claim Date", "Subject", "Key Statement"]
    for i, h in enumerate(headers):
        tbl.rows[0].cells[i].text = h
    rows = [
        ("2026-11-14", "Marcus Vance", "Claimed departure from office at 18:00; denied late-night access."),
        ("2026-11-14", "Marcus Vance", "Denied connecting removable drive USB-9942-XK to WKSTN-FIN-04."),
        ("2026-11-14", "David Chen", "Reported unexpected MFA prompt at 23:02 UTC."),
    ]
    for r_idx, vals in enumerate(rows, start=1):
        for c_idx, v in enumerate(vals):
            tbl.rows[r_idx].cells[c_idx].text = v

    doc.save(str(path))
    return path


def make_csv(out_dir: Path) -> Path:
    path = out_dir / "network_traffic.csv"
    rows = [
        ["timestamp", "src_ip", "dst_ip", "dst_domain", "port", "bytes_mb", "user", "action", "host"],
        ["2026-11-14T16:10:02Z", "10.20.4.18", "142.250.190.46", "workspace.google.com", "443", "12.4", "marcus.vance@meridian.local", "ALLOW", "WKSTN-FIN-04"],
        ["2026-11-14T17:45:19Z", "10.20.4.22", "52.96.166.130", "outlook.office365.com", "443", "4.8", "david.chen@meridian.local", "ALLOW", "WKSTN-FIN-09"],
        ["2026-11-14T22:28:11Z", "10.20.4.18", "185.220.101.45", "filesync-drop.cloud", "443", "820.5", "marcus.vance@meridian.local", "EXFIL_UPLOAD", "WKSTN-FIN-04"],
        ["2026-11-14T22:34:47Z", "10.20.4.18", "185.220.101.45", "filesync-drop.cloud", "443", "910.2", "marcus.vance@meridian.local", "EXFIL_UPLOAD", "WKSTN-FIN-04"],
        ["2026-11-14T22:41:22Z", "10.20.4.18", "185.220.101.45", "filesync-drop.cloud", "443", "670.1", "marcus.vance@meridian.local", "EXFIL_UPLOAD", "WKSTN-FIN-04"],
        ["2026-11-14T23:02:11Z", "198.51.100.77", "10.20.1.5", "vpn.meridian.local", "443", "0.2", "david.chen@meridian.local", "BLOCKED_MFA", "SRV-VPN-01"],
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(rows)
    return path


def make_json(out_dir: Path) -> Path:
    path = out_dir / "access_events.json"
    data = {
        "source_system": "Meridian Physical & IAM Audit Export",
        "exported_at": "2026-11-15T08:15:00Z",
        "events": [
            {
                "event_id": "EVT-1001",
                "timestamp": "2026-11-14T17:58:03Z",
                "actor": "Marcus Vance",
                "email": "marcus.vance@meridian.local",
                "event_type": "BADGE_EXIT",
                "location": "Main Lobby Turnstile",
                "device": "BADGE-4412",
                "details": "Normal evening departure recorded at main lobby.",
            },
            {
                "event_id": "EVT-1002",
                "timestamp": "2026-11-14T22:14:29Z",
                "actor": "Marcus Vance",
                "email": "marcus.vance@meridian.local",
                "event_type": "BADGE_ENTRY",
                "location": "Server Room Door B",
                "device": "BADGE-4412",
                "details": "After-hours badge access granted to Marcus Vance at Server Room Door B.",
            },
            {
                "event_id": "EVT-1003",
                "timestamp": "2026-11-14T22:18:05Z",
                "actor": "Marcus Vance",
                "email": "marcus.vance@meridian.local",
                "event_type": "USB_MOUNTED",
                "host": "WKSTN-FIN-04",
                "device": "USB-9942-XK",
                "details": "Removable storage device USB-9942-XK connected and mounted on WKSTN-FIN-04.",
            },
            {
                "event_id": "EVT-1004",
                "timestamp": "2026-11-14T22:45:00Z",
                "actor": "Marcus Vance",
                "email": "marcus.vance@meridian.local",
                "event_type": "SIEM_ALERT",
                "host": "WKSTN-FIN-04",
                "destination_ip": "185.220.101.45",
                "details": "Critical DLP alert: 2.4 GB archive Q4_Mergers_Backup.7z uploaded to filesync-drop.cloud.",
            },
            {
                "event_id": "EVT-1005",
                "timestamp": "2026-11-14T22:52:41Z",
                "actor": "Marcus Vance",
                "email": "marcus.vance@meridian.local",
                "event_type": "BADGE_EXIT",
                "location": "Side Garage Door",
                "device": "BADGE-4412",
                "details": "Marcus Vance exited building via Side Garage Door.",
            },
        ],
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def make_logs_and_notes(out_dir: Path) -> list[Path]:
    log_path = out_dir / "firewall_syslog.log"
    log_lines = [
        "2026-11-14T22:15:10Z INFO FW-EDGE-01 src=10.20.4.18 host=WKSTN-FIN-04 user=marcus.vance@meridian.local msg=Authenticated Kerberos session opened",
        "2026-11-14T22:19:10Z WARN FW-EDGE-01 src=10.20.4.18 dst=10.20.1.20 host=WKSTN-FIN-04 msg=Large SMB read from FIN-SRV-01 Mergers folder",
        "2026-11-14T22:28:09Z ALERT FW-EDGE-01 src=10.20.4.18 dst=185.220.101.45 domain=filesync-drop.cloud port=443 msg=High outbound TLS burst detected (2.4 GB total)",
        "2026-11-14T22:45:01Z CRITICAL SIEM-01 rule=EXFIL-09 user=marcus.vance@meridian.local host=WKSTN-FIN-04 dst=185.220.101.45 msg=Triggered exfiltration alert for Q4_Mergers_Backup.7z",
        "2026-11-14T23:02:11Z WARN VPN-01 src=198.51.100.77 user=david.chen@meridian.local msg=MFA challenge rejected; login blocked",
    ]
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    # Exact duplicate file (FOR05 SHA-256 test)
    dup_log_path = out_dir / "firewall_syslog_backup_copy.log"
    shutil.copyfile(log_path, dup_log_path)

    notes_path = out_dir / "investigator_notes.txt"
    notes_path.write_text(
        "FORENSIQ Field Notes — Case FRQ-2026-001\n"
        "Lead Investigator: Elena Rostova (elena.rostova@meridian.local)\n\n"
        "Summary: Evidence links Marcus Vance (marcus.vance@meridian.local) and workstation WKSTN-FIN-04 "
        "to an unauthorized 2.4 GB transfer to 185.220.101.45 (filesync-drop.cloud) on 2026-11-14.\n\n"
        "Note on alternate IP: Security vendor threat feed briefly flagged 203.0.113.55 as a possible staging "
        "relay for Marcus Vance, requiring secondary verification against ISP logs.\n\n"
        "Two copies of the workstation screenshot were recovered — one original PNG and one resized JPEG "
        "sent via internal chat — plus a backup copy of firewall_syslog.log.\n",
        encoding="utf-8",
    )
    return [log_path, dup_log_path, notes_path]


def make_images(out_dir: Path) -> list[Path]:
    # 1. Original synthetic forensic screenshot (rich structured layout so pHash is distinct & meaningful)
    w, h = 960, 540
    img = Image.new("RGB", (w, h), color=(240, 244, 250))
    d = ImageDraw.Draw(img)

    # Top navy bar
    d.rectangle([0, 0, w, 58], fill=(15, 37, 87))
    d.rectangle([22, 16, 48, 42], fill=(59, 130, 246))
    d.rectangle([62, 22, 280, 36], fill=(226, 232, 240))
    d.rectangle([820, 18, 932, 40], fill=(220, 38, 38))

    # Left dark panel
    d.rectangle([0, 58, 220, h], fill=(22, 42, 92))
    for i in range(6):
        y0 = 90 + i * 54
        d.rectangle([22, y0, 196, y0 + 30], fill=(42, 68, 132) if i != 2 else (255, 255, 255))

    # Main content blocks representing transfer dashboard
    d.rectangle([248, 84, 932, 210], fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    d.rectangle([274, 110, 540, 132], fill=(15, 37, 87))
    d.rectangle([274, 152, 890, 180], fill=(226, 232, 240))
    d.rectangle([274, 152, 740, 180], fill=(185, 28, 28))  # upload progress bar

    # Data table rows
    d.rectangle([248, 236, 932, 510], fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    for r in range(5):
        ry = 266 + r * 46
        d.rectangle([270, ry, 910, ry + 30], fill=(241, 245, 249) if r % 2 == 0 else (226, 232, 240))
        d.rectangle([282, ry + 8, 430, ry + 22], fill=(30, 58, 138))
        d.rectangle([680, ry + 8, 880, ry + 22], fill=(217, 119, 6) if r == 1 else (100, 116, 139))

    orig_path = out_dir / "workstation_screenshot_orig.png"
    img.save(str(orig_path), format="PNG")

    # 2. Near-duplicate: resized & recompressed JPEG (different SHA-256, very small pHash Hamming distance!)
    resized = img.resize((640, 360), Image.Resampling.LANCZOS)
    near_jpg = out_dir / "workstation_screenshot_resized.jpg"
    resized.save(str(near_jpg), format="JPEG", quality=78)

    # 3. Near-duplicate: subtle annotation stamp added in corner
    annotated = img.copy()
    ad = ImageDraw.Draw(annotated)
    ad.rectangle([760, 480, 940, 520], fill=(254, 243, 199), outline=(180, 83, 9), width=2)
    ad.rectangle([776, 495, 924, 505], fill=(180, 83, 9))
    near_ann = out_dir / "workstation_screenshot_annotated.png"
    annotated.save(str(near_ann), format="PNG")

    # 4. Completely unrelated image (to verify NO false-positive near-duplicate)
    unrel = Image.new("RGB", (600, 600), color=(20, 83, 45))
    ud = ImageDraw.Draw(unrel)
    ud.ellipse([60, 60, 540, 540], fill=(234, 179, 8), outline=(255, 255, 255), width=8)
    ud.polygon([(300, 110), (470, 430), (130, 430)], fill=(15, 23, 42))
    ud.ellipse([235, 255, 365, 385], fill=(239, 68, 68))
    unrel_path = out_dir / "badge_emblem_unrelated.png"
    unrel.save(str(unrel_path), format="PNG")

    return [orig_path, near_jpg, near_ann, unrel_path]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    created = [
        make_pdf(OUT_DIR),
        make_docx(OUT_DIR),
        make_csv(OUT_DIR),
        make_json(OUT_DIR),
        *make_logs_and_notes(OUT_DIR),
        *make_images(OUT_DIR),
    ]
    print(f"Generated {len(created)} synthetic forensic evidence files in {OUT_DIR}:")
    for p in created:
        print(f"  - {p.name} ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
