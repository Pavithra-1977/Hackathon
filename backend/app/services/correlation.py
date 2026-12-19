import hashlib
import ipaddress
import re
from collections import Counter, defaultdict
from typing import Any

import networkx as nx

from app.schemas import ContradictionItem, CorrelationResponse, EdgeSourceRef, GraphEdge, GraphNode

IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
DOMAIN_RE = re.compile(r"\b(?:[a-zA-Z0-9-]+\.)+(?:com|net|org|io|cloud|biz|ru|cn|xyz|co|local|internal)\b", re.IGNORECASE)
USB_RE = re.compile(r"\b(?:USB[-_A-Z0-9]{3,}|DEV[-_A-Z0-9]{3,}|S/N[:\s]*[A-Z0-9-]{4,}|WKSTN[-_A-Z0-9]+|SRV[-_A-Z0-9]+|HOST[-_A-Z0-9]+)\b", re.IGNORECASE)
USER_FIELD_RE = re.compile(r"(?:user(?:name)?|employee|suspect|actor|subject|account|owner)\s*[:=]\s*([A-Za-z][A-Za-z0-9._ -]{2,32})", re.IGNORECASE)
NAME_RE = re.compile(r"\b([A-Z][a-z]{2,15}\s+[A-Z][a-z]{2,15})\b")

NON_PERSON_PHRASES = {
    "Perceptual Hash", "Difference Hash", "Color Mode", "Image Metadata", "Sha Digest",
    "Case Number", "Incident Report", "Access Log", "Usb Device", "File Transfer",
    "Executive Summary", "Audit Trail", "Network Traffic", "Security Alert", "Cloud Storage",
    "Data Exfiltration", "Witness Statement", "Digital Evidence", "Ip Address", "Remote Access",
    "Internal Server", "Human Resources", "Chief Financial", "Vice President", "Lead Investigator",
    "Badge Access", "Entry Door", "Main Lobby", "Server Room", "Data Center", "Forensic Report",
    "United States", "New York", "San Francisco", "Table Row", "Object Part", "Google Drive",
    "Lobby Turnstile", "Garage Door", "Side Garage", "Kingston Data", "Incident Trigger",
    "Internal Investigation", "Witness Interview", "Statement Summary", "Interview Date",
    "Claim Date", "Key Statement", "Preservation Summary", "Recommended Actions",
    "Next Steps", "Removable Media", "Operation Meridian", "Meridian Corp", "Meridian Physical",
    "Meridian Finance", "Field Notes", "Confidential Internal", "Normal Evening",
}

NOISE_NAME_WORDS = {
    "Log", "Report", "Hash", "File", "Record", "Page", "Table", "Access", "Transfer",
    "Policy", "Review", "Detective", "Officer", "Agent", "Analyst", "Senior", "Door",
    "Room", "Lobby", "Garage", "Drive", "Backup", "Summary", "Date", "Note", "Notes",
    "Statement", "Interview", "Trigger", "Alert", "Event", "Events", "Export", "Host",
    "Device", "Folder", "Session", "Server", "Window", "Windows", "Audit", "Action",
    "Actions", "Steps", "Key", "Claim", "Media", "Corp", "Finance", "Physical", "Internal",
    "Confidential", "Meridian", "Operation", "System", "Network", "Traffic", "Source",
    "Large", "High", "Critical", "Recommended", "Recovered", "Unapproved", "Authorized",
    "Unauthorized", "Security", "Vendor", "Threat", "Feed", "Normal", "Evening", "After",
    "Removable", "Personal", "External", "Primary", "Secondary", "Unexpected", "Main", "Side",
}

DATE_ISO_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2})(?::(\d{2}))?Z?)?\b")
TIME_ONLY_RE = re.compile(r"\b(\d{1,2}:\d{2})(?::\d{2})?\s*([APMapm]{2})?\b")


def _deterministic_contradiction_id(
    case_id: str,
    category: str,
    entity: str,
    file_a: str,
    ref_a: str,
    file_b: str,
    ref_b: str,
) -> str:
    raw = f"{case_id}|{category}|{entity.lower()}|{file_a}|{ref_a}|{file_b}|{ref_b}"
    return "ctr_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _valid_ip(candidate: str) -> bool:
    try:
        ip = ipaddress.ip_address(candidate)
        return str(ip) not in {"0.0.0.0", "255.255.255.255"}
    except ValueError:
        return False


def extract_entities(text: str) -> list[tuple[str, str]]:
    """Return list of (entity_type, canonical_label) found in text."""
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(etype: str, label: str) -> None:
        clean = re.sub(r"\s+", " ", label).strip(" .,;:()[]'\"")
        if not clean or len(clean) < 3:
            return
        key = (etype, clean.lower())
        if key not in seen:
            seen.add(key)
            found.append((etype, clean))

    for m in IP_RE.findall(text):
        if _valid_ip(m):
            add("ip", m)

    for m in EMAIL_RE.findall(text):
        add("email", m.lower())

    email_domains = {m.split("@")[-1].lower() for m in EMAIL_RE.findall(text)}
    for m in DOMAIN_RE.findall(text):
        dl = m.lower()
        if dl not in email_domains and not dl.endswith((".pdf", ".csv", ".txt", ".json", ".docx", ".png", ".jpg")):
            add("domain", dl)

    for m in USB_RE.findall(text):
        add("device", m.upper())

    for m in USER_FIELD_RE.findall(text):
        cleaned = m.split("|")[0].split(",")[0].strip()
        if "@" in cleaned or "." in cleaned or len(cleaned.split()) > 3:
            continue
        if cleaned.lower() not in {"unknown", "none", "null", "true", "false", "system", "admin", "n/a"}:
            add("person", cleaned)

    for m in NAME_RE.findall(text):
        parts = m.split()
        if m not in NON_PERSON_PHRASES and not any(w in NOISE_NAME_WORDS for w in parts):
            add("person", m)

    return found


def _parse_hhmm(time_str: str, ampm: str | None = None) -> int | None:
    try:
        h_s, m_s = time_str.split(":")
        h, m = int(h_s), int(m_s)
        if ampm:
            ap = ampm.upper()
            if ap == "PM" and h != 12:
                h += 12
            elif ap == "AM" and h == 12:
                h = 0
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h * 60 + m
    except Exception:
        return None
    return None


def _load_reviews(conn: Any, case_id: str) -> dict[str, dict[str, Any]]:
    try:
        rows = conn.execute(
            """
            SELECT contradiction_id, review_status, reviewer_note, reviewed_by, reviewed_at
            FROM contradiction_reviews
            WHERE case_id = ?
            """,
            (case_id,),
        ).fetchall()
        return {r["contradiction_id"]: dict(r) for r in rows}
    except Exception:
        return {}


def detect_contradictions(conn: Any, case_id: str) -> list[dict[str, Any]]:
    """
    Compare non-duplicate evidence sources to detect potential discrepancies:
    1. STATEMENT_VS_LOG_CONFLICT: Denial/alibi statement vs active technical/physical access log.
    2. TIMESTAMP_ALIBI_CONFLICT: Time claims separated by >= 60 minutes on the same incident date.
    3. CONFLICTING_IP_ATTRIBUTION: Same person linked to distinct IP addresses across separate files.
    4. IDENTITY_CONFLICT: Same device/workstation attributed to different primary individuals on the same date.
    Always excludes exact duplicate files so duplicates never count as independent corroboration.
    """
    rows = conn.execute(
        """
        SELECT c.id, c.evidence_id, c.source_filename, c.reference_label, c.content,
               c.timestamp_hint, e.sha256_hash
        FROM evidence_chunks c
        JOIN evidence_files e ON e.id = c.evidence_id
        WHERE c.case_id = ? AND e.is_exact_duplicate = 0
        ORDER BY c.source_filename ASC, c.chunk_index ASC
        """,
        (case_id,),
    ).fetchall()

    reviews = _load_reviews(conn, case_id)

    denial_words = (
        "denied", "never", "did not", "was not", "left the office", "left at",
        "went home", "claimed", "no usb", "not connected", "offline", "absent",
    )
    activity_words = (
        "badge_entry", "usb_mounted", "siem_alert", "exfil_upload", "login", "logged in",
        "authenticated", "connected", "uploaded", "exfiltrat", "transferred", "entered",
        "access granted", "copied",
    )

    person_date_denials: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    person_date_actions: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    entity_ips_by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    device_date_users: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for r in rows:
        content = r["content"]
        low = content.lower()
        is_routine_exit = "badge_exit" in low or "normal evening departure" in low
        ents = extract_entities(content)
        persons = [label for et, label in ents if et == "person"]
        ips = [label for et, label in ents if et == "ip"]
        devices = [label for et, label in ents if et == "device"]

        # Strip administrative header dates (report/interview/export dates)
        cleaned_for_dates = re.sub(
            r"(?:interview\s+date|date\s+opened|report\s+date|exported[_\s]+at|created[_\s]+at|file\s+date)\s*[:=]\s*\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?Z?)?",
            "",
            content,
            flags=re.IGNORECASE,
        )
        dates = [m[0] for m in DATE_ISO_RE.findall(cleaned_for_dates)]
        if r["timestamp_hint"] and not dates:
            dm = re.search(r"\d{4}-\d{2}-\d{2}", r["timestamp_hint"])
            if dm:
                dates.append(dm.group(0))

        times_min: list[tuple[str, int]] = []
        for hm, ap in TIME_ONLY_RE.findall(content):
            mins = _parse_hhmm(hm, ap or None)
            if mins is not None:
                lbl = f"{hm} {ap}".strip() if ap else hm
                times_min.append((lbl, mins))

        rec = {
            "chunk_id": r["id"],
            "evidence_id": r["evidence_id"],
            "source_filename": r["source_filename"],
            "reference_label": r["reference_label"],
            "sha256_prefix": r["sha256_hash"][:16],
            "excerpt": content[:260] + ("…" if len(content) > 260 else ""),
            "times": times_min,
            "ips": ips,
        }

        has_denial = any(w in low for w in denial_words)
        has_action = (not is_routine_exit) and any(w in low for w in activity_words)

        for p in persons:
            for d in dates:
                key = (p.lower(), d)
                if has_denial:
                    if "interviewer:" in low and p.lower() in low.split("statement")[0]:
                        continue
                    person_date_denials[key].append({"person": p, "date": d, **rec})
                if has_action and not has_denial:
                    person_date_actions[key].append({"person": p, "date": d, **rec})
            for ip in ips:
                entity_ips_by_file[p.lower()].append({"person": p, "ip": ip, **rec})

        # Track explicit device/host attribution for identity-conflict detection
        if len(persons) == 1 and devices and "interviewer:" not in low and "note:" not in low:
            for dev in devices:
                if dev.startswith(("WKSTN-", "USB-", "DEV-")):
                    for d in dates:
                        device_date_users[(dev, d)].append({"person": persons[0], "device": dev, "date": d, **rec})

    contradictions: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str, str]] = set()

    def attach_item(
        category: str,
        severity: str,
        entity: str,
        summary: str,
        explanation: str,
        ev_a: dict[str, Any],
        ev_b: dict[str, Any],
    ) -> None:
        cid = _deterministic_contradiction_id(
            case_id,
            category,
            entity,
            ev_a["source_filename"],
            ev_a["reference_label"],
            ev_b["source_filename"],
            ev_b["reference_label"],
        )
        rev = reviews.get(cid)
        contradictions.append(
            {
                "id": cid,
                "severity": severity,
                "category": category,
                "entity": entity,
                "summary": summary,
                "explanation": explanation,
                "detection_origin": "AI_RULE_ANALYSIS",
                "review_status": rev["review_status"] if rev else "POSSIBLE_DISCREPANCY",
                "reviewer_note": rev["reviewer_note"] if rev else "",
                "reviewed_by": rev["reviewed_by"] if rev else None,
                "reviewed_at": rev["reviewed_at"] if rev else None,
                "evidence_a": {
                    "evidence_id": ev_a["evidence_id"],
                    "source_filename": ev_a["source_filename"],
                    "reference_label": ev_a["reference_label"],
                    "sha256_prefix": ev_a["sha256_prefix"],
                    "excerpt": ev_a["excerpt"],
                },
                "evidence_b": {
                    "evidence_id": ev_b["evidence_id"],
                    "source_filename": ev_b["source_filename"],
                    "reference_label": ev_b["reference_label"],
                    "sha256_prefix": ev_b["sha256_prefix"],
                    "excerpt": ev_b["excerpt"],
                },
            }
        )

    # Rule 1 & 2: Denial/alibi statement vs technical/access activity log on same incident date
    for (person_l, date_s), denials in person_date_denials.items():
        actions = person_date_actions.get((person_l, date_s), [])
        for den in denials:
            for act in actions:
                if den["source_filename"] == act["source_filename"]:
                    continue
                dedup_key = (person_l, date_s, den["source_filename"], act["source_filename"])
                if dedup_key in seen_pairs:
                    continue

                category = "STATEMENT_VS_LOG_CONFLICT"
                severity = "HIGH"
                summary = (
                    f"{den['person']} has conflicting records on {date_s}: "
                    f"{den['source_filename']} ({den['reference_label']}) records a denial/alibi statement, "
                    f"while {act['source_filename']} ({act['reference_label']}) logs active system/access activity."
                )
                explanation = (
                    f"The witness/statement source contains denial or absence language for {den['person']} on {date_s}, "
                    f"whereas an independent non-duplicate telemetry record logs active access/system events attributed "
                    f"to the same individual on that date. Verify timezone alignment and physical badge possession before confirming."
                )

                if den["times"] and act["times"]:
                    d_lbl, d_min = den["times"][0]
                    a_lbl, a_min = act["times"][-1]
                    diff_mins = abs(a_min - d_min)
                    if diff_mins >= 60:
                        category = "TIMESTAMP_ALIBI_CONFLICT"
                        hrs = diff_mins // 60
                        rem = diff_mins % 60
                        summary = (
                            f"Timeline conflict for {den['person']} on {date_s}: "
                            f"{den['source_filename']} ({den['reference_label']}) cites {d_lbl}, "
                            f"whereas {act['source_filename']} ({act['reference_label']}) records activity at {a_lbl}."
                        )
                        explanation = (
                            f"Reported timestamp ({d_lbl}) and logged event timestamp ({a_lbl}) differ by "
                            f"{hrs}h {rem}m on {date_s}. This may indicate an inaccurate statement, clock skew, "
                            f"or an unacknowledged timezone offset — verify original source clocks before confirming."
                        )

                seen_pairs.add(dedup_key)
                attach_item(category, severity, den["person"], summary, explanation, den, act)
                if len(contradictions) >= 12:
                    return contradictions

    # Rule 3: Same person associated with distinct IPs across independent files
    for person_l, recs in entity_ips_by_file.items():
        distinct_ips = {r["ip"] for r in recs}
        distinct_files = {r["source_filename"] for r in recs}
        if len(distinct_ips) >= 2 and len(distinct_files) >= 2:
            first = recs[0]
            second = next(
                (x for x in recs[1:] if x["ip"] != first["ip"] and x["source_filename"] != first["source_filename"]),
                None,
            )
            if second:
                attach_item(
                    "CONFLICTING_IP_ATTRIBUTION",
                    "MEDIUM",
                    first["person"],
                    (
                        f"Multiple IP addresses attributed to {first['person']}: "
                        f"{first['ip']} in {first['source_filename']} ({first['reference_label']}) vs. "
                        f"{second['ip']} in {second['source_filename']} ({second['reference_label']})."
                    ),
                    (
                        f"Two separate evidence files link {first['person']} to different IP addresses "
                        f"({first['ip']} and {second['ip']}). This could reflect secondary relay/NAT/VPN hops, "
                        f"shared infrastructure, or an unverified threat-feed attribution."
                    ),
                    first,
                    second,
                )

    # Rule 4: Same device/workstation attributed to two different individuals on the same date
    for (dev, date_s), recs in device_date_users.items():
        distinct_users = {r["person"].lower() for r in recs}
        if len(distinct_users) >= 2:
            first = recs[0]
            second = next(
                (x for x in recs[1:] if x["person"].lower() != first["person"].lower() and x["source_filename"] != first["source_filename"]),
                None,
            )
            if second:
                attach_item(
                    "IDENTITY_CONFLICT",
                    "HIGH",
                    dev,
                    (
                        f"Device {dev} attributed to different users on {date_s}: "
                        f"{first['person']} ({first['source_filename']}) vs. "
                        f"{second['person']} ({second['source_filename']})."
                    ),
                    (
                        f"Independent sources assign activity on {dev} on {date_s} to two different individuals "
                        f"({first['person']} and {second['person']}). Investigate potential shared workstation use, "
                        f"credential misuse, or misattribution."
                    ),
                    first,
                    second,
                )

    return contradictions


def build_correlation_graph(conn: Any, case_id: str, max_nodes: int = 55) -> CorrelationResponse:
    """
    Build a NetworkX graph connecting users/people, IPs, emails, domains, devices,
    AND original non-duplicate evidence files. Every edge records its source file(s)
    and exact reference labels.
    """
    rows = conn.execute(
        """
        SELECT c.id, c.evidence_id, c.source_filename, c.reference_label, c.content
        FROM evidence_chunks c
        JOIN evidence_files e ON e.id = c.evidence_id
        WHERE c.case_id = ? AND e.is_exact_duplicate = 0
        """,
        (case_id,),
    ).fetchall()

    G = nx.Graph()
    entity_mentions: Counter[str] = Counter()
    entity_files: dict[str, set[str]] = defaultdict(set)
    file_node_ids: dict[str, str] = {}
    edge_files: dict[tuple[str, str], set[str]] = defaultdict(set)
    edge_sources: dict[tuple[str, str], dict[tuple[str, str], EdgeSourceRef]] = defaultdict(dict)
    edge_relations: dict[tuple[str, str], str] = {}

    def record_edge_source(u: str, v: str, ev_id: str, fname: str, ref_label: str, rel: str) -> None:
        key = tuple(sorted((u, v)))
        edge_files[key].add(fname)
        src_key = (ev_id, ref_label)
        if src_key not in edge_sources[key] and len(edge_sources[key]) < 8:
            edge_sources[key][src_key] = EdgeSourceRef(
                evidence_id=ev_id,
                source_filename=fname,
                reference_label=ref_label,
            )
        edge_relations[key] = rel
        if G.has_edge(u, v):
            G[u][v]["weight"] += 1
        else:
            G.add_edge(u, v, weight=1)

    for r in rows:
        ents = extract_entities(r["content"])
        if not ents:
            continue
        fname = r["source_filename"]
        ev_id = r["evidence_id"]
        ref_label = r["reference_label"]

        # Create file node representing original non-duplicate evidence artifact
        file_nid = f"file:{ev_id}"
        file_node_ids[file_nid] = ev_id
        entity_mentions[file_nid] += 1
        entity_files[file_nid].add(fname)
        if not G.has_node(file_nid):
            G.add_node(file_nid, label=fname, type="file", evidence_id=ev_id)

        node_ids: list[str] = []
        for etype, label in ents:
            nid = f"{etype}:{label.lower()}"
            node_ids.append(nid)
            entity_mentions[nid] += 1
            entity_files[nid].add(fname)
            if not G.has_node(nid):
                G.add_node(nid, label=label, type=etype, evidence_id=None)
            # Connect entity directly to the original evidence file
            record_edge_source(nid, file_nid, ev_id, fname, ref_label, "mentioned_in")

        # Connect co-occurring entities within the same evidence chunk
        for i in range(len(node_ids)):
            for j in range(i + 1, len(node_ids)):
                u, v = sorted((node_ids[i], node_ids[j]))
                if u == v:
                    continue
                record_edge_source(u, v, ev_id, fname, ref_label, "co_occurs_with")

    ranked_nodes = sorted(
        G.nodes(data=True),
        key=lambda item: (entity_mentions[item[0]] + G.degree(item[0])),
        reverse=True,
    )[:max_nodes]
    keep_ids = {nid for nid, _ in ranked_nodes}
    subG = G.subgraph(keep_ids)

    nodes: list[GraphNode] = []
    type_counts: Counter[str] = Counter()
    for nid, data in subG.nodes(data=True):
        etype = data["type"]
        type_counts[etype] += 1
        nodes.append(
            GraphNode(
                id=nid,
                label=data["label"],
                type=etype,
                weight=int(entity_mentions[nid] + subG.degree(nid)),
                degree=int(subG.degree(nid)),
                mentions=int(entity_mentions[nid]),
                evidence_files=sorted(entity_files[nid]),
                evidence_id=data.get("evidence_id"),
            )
        )

    edges: list[GraphEdge] = []
    for u, v, data in subG.edges(data=True):
        pair_key = tuple(sorted((u, v)))
        edges.append(
            GraphEdge(
                source=u,
                target=v,
                weight=int(data.get("weight", 1)),
                evidence_files=sorted(edge_files.get(pair_key, set())),
                evidence_sources=list(edge_sources.get(pair_key, {}).values()),
                relation=edge_relations.get(pair_key, "co_occurs_with"),
            )
        )

    raw_contradictions = detect_contradictions(conn, case_id)
    contradictions = [ContradictionItem(**c) for c in raw_contradictions]
    confirmed_cnt = sum(1 for c in contradictions if c.review_status == "CONFIRMED_CONTRADICTION")

    connected_components = nx.number_connected_components(subG) if subG.number_of_nodes() > 0 else 0
    density = round(nx.density(subG), 3) if subG.number_of_nodes() > 1 else 0.0

    return CorrelationResponse(
        case_id=case_id,
        nodes=nodes,
        edges=edges,
        entity_summary=dict(type_counts),
        contradictions=contradictions,
        stats={
            "total_entities": G.number_of_nodes(),
            "displayed_nodes": len(nodes),
            "displayed_edges": len(edges),
            "connected_components": connected_components,
            "graph_density": density,
            "contradictions_found": len(contradictions),
            "confirmed_contradictions": confirmed_cnt,
            "possible_discrepancies": sum(1 for c in contradictions if c.review_status == "POSSIBLE_DISCREPANCY"),
        },
    )
