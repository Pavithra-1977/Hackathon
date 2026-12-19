import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.schemas import TimelineEvent, TimelineResponse
from app.services.correlation import extract_entities

NAMED_TZ_OFFSETS: dict[str, tuple[str, int]] = {
    "UTC": ("UTC", 0),
    "GMT": ("GMT", 0),
    "Z": ("UTC (Z)", 0),
    "IST": ("IST (UTC+05:30)", 330),
    "BST": ("BST (UTC+01:00)", 60),
    "CET": ("CET (UTC+01:00)", 60),
    "CEST": ("CEST (UTC+02:00)", 120),
    "EST": ("EST (UTC-05:00)", -300),
    "EDT": ("EDT (UTC-04:00)", -240),
    "CST": ("CST (UTC-06:00)", -360),
    "CDT": ("CDT (UTC-05:00)", -300),
    "MST": ("MST (UTC-07:00)", -420),
    "MDT": ("MDT (UTC-06:00)", -360),
    "PST": ("PST (UTC-08:00)", -480),
    "PDT": ("PDT (UTC-07:00)", -420),
}

TZ_SUFFIX_RE = re.compile(
    r"(Z|[+-]\d{2}:\d{2}|[+-]\d{4}|\b(?:UTC|GMT|IST|BST|CET|CEST|EST|EDT|CST|CDT|MST|MDT|PST|PDT)\b)$",
    re.IGNORECASE,
)

EVENT_DATE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:\s*(?:Z|[+-]\d{2}:?\d{2}|UTC|GMT|IST|EST|EDT|CST|CDT|MST|MDT|PST|PDT|CET|CEST|BST))?)\b",
            re.IGNORECASE,
        ),
        "second",
    ),
    (
        re.compile(
            r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?:\s*(?:Z|[+-]\d{2}:?\d{2}|UTC|GMT|IST|EST|EDT|CST|CDT|MST|MDT|PST|PDT|CET|CEST|BST))?)\b",
            re.IGNORECASE,
        ),
        "minute",
    ),
    (re.compile(r"\b(\d{4}:\d{2}:\d{2}\s+\d{2}:\d{2}:\d{2})\b"), "second"),
    (re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"), "day"),
    (
        re.compile(
            r"\b(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}(?::\d{2})?(?:\s*(?:UTC|GMT|IST|EST|EDT|CST|CDT|MST|MDT|PST|PDT))?)\b",
            re.IGNORECASE,
        ),
        "minute",
    ),
    (re.compile(r"\b(\d{2}/\d{2}/\d{4})\b"), "day"),
]


def _extract_tz(raw: str) -> tuple[str, timezone, str, bool]:
    """
    Strip timezone token from timestamp string.
    Returns (core_str, tzinfo, original_tz_label, timezone_assumed).
    """
    s = raw.strip()
    m = TZ_SUFFIX_RE.search(s)
    if not m:
        return s, timezone.utc, "UTC (assumed)", True
    tok = m.group(1).strip()
    core = s[: m.start()].strip()
    up = tok.upper()
    if up in NAMED_TZ_OFFSETS:
        label, mins = NAMED_TZ_OFFSETS[up]
        return core, timezone(timedelta(minutes=mins)), label, False
    # Numeric offset like +05:30, -04:00, +0530
    digits = tok[1:].replace(":", "")
    sign = 1 if tok[0] == "+" else -1
    if len(digits) == 4 and digits.isdigit():
        hh = int(digits[:2])
        mm = int(digits[2:])
        if hh <= 14 and mm <= 59:
            offset_mins = sign * (hh * 60 + mm)
            label = f"UTC{tok[0]}{hh:02d}:{mm:02d}"
            return core, timezone(timedelta(minutes=offset_mins)), label, False
    return core, timezone.utc, "UTC (assumed)", True


def _parse_dt(raw: str) -> tuple[datetime | None, str, str, bool]:
    """
    Parse raw timestamp string while preserving original timezone info.
    Returns (utc_aware_datetime, precision, original_tz_label, timezone_assumed).
    """
    core, tzinfo, tz_label, assumed = _extract_tz(raw)
    core = core.replace("T", " ")
    # Remove fractional seconds if present
    core = re.sub(r"\.\d+$", "", core)

    fmts = [
        ("%Y-%m-%d %H:%M:%S", "second"),
        ("%Y-%m-%d %H:%M", "minute"),
        ("%Y:%m:%d %H:%M:%S", "second"),
        ("%Y-%m-%d", "day"),
        ("%d/%m/%Y %H:%M:%S", "second"),
        ("%d/%m/%Y %H:%M", "minute"),
        ("%m/%d/%Y %H:%M:%S", "second"),
        ("%m/%d/%Y %H:%M", "minute"),
        ("%d/%m/%Y", "day"),
        ("%m/%d/%Y", "day"),
    ]
    for fmt, prec in fmts:
        try:
            naive = datetime.strptime(core, fmt)
            if 1990 <= naive.year <= 2035:
                aware_orig = naive.replace(tzinfo=tzinfo)
                aware_utc = aware_orig.astimezone(timezone.utc)
                return aware_utc, prec, tz_label, assumed
        except ValueError:
            continue
    return None, "day", "UTC (assumed)", True


def _parse_filter_bound(raw: str | None, is_end: bool = False) -> datetime | None:
    if not raw or not raw.strip():
        return None
    dt, prec, _, _ = _parse_dt(raw.strip())
    if dt is None:
        return None
    if is_end and prec == "day":
        return dt + timedelta(hours=23, minutes=59, seconds=59)
    return dt


def _classify_category(text: str) -> str:
    low = text.lower()
    if any(k in low for k in ("exfiltrat", "upload", "transfer", "megabyte", "gb ", "cloud", "mega.nz", "archive", "zip", "copied")):
        return "EXFILTRATION"
    if any(k in low for k in ("usb", "removable", "flash drive", "device", "mounted")):
        return "DEVICE_ACTIVITY"
    if any(k in low for k in ("badge", "door", "entered", "lobby", "server room", "building", "exit")):
        return "PHYSICAL_ACCESS"
    if any(k in low for k in ("login", "logged", "auth", "vpn", "ssh", "password", "failed")):
        return "AUTHENTICATION"
    if any(k in low for k in ("denied", "interview", "statement", "alibi", "claimed", "testimony")):
        return "WITNESS_STATEMENT"
    if any(k in low for k in ("email", "sent", "received", "message", "chat", "mail")):
        return "COMMUNICATION"
    if any(k in low for k in ("alert", "incident", "malware", "blocked", "firewall", "siem")):
        return "SECURITY_ALERT"
    return "GENERAL"


def build_timeline(
    conn: Any,
    case_id: str | None,
    evidence_id: str | None = None,
    source_filename: str | None = None,
    category: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    include_date_only: bool = True,
) -> TimelineResponse:
    clauses = ["e.is_exact_duplicate = 0"]
    params: list[Any] = []
    if case_id:
        clauses.append("c.case_id = ?")
        params.append(case_id)

    rows = conn.execute(
        f"""
        SELECT c.id, c.case_id, cs.case_number, c.evidence_id, c.source_filename,
               c.reference_label, c.page_number, c.record_index, c.content,
               c.timestamp_hint, e.file_type
        FROM evidence_chunks c
        JOIN evidence_files e ON e.id = c.evidence_id
        JOIN cases cs ON cs.id = c.case_id
        WHERE {' AND '.join(clauses)}
        """,
        params,
    ).fetchall()

    start_dt = _parse_filter_bound(start_time, is_end=False)
    end_dt = _parse_filter_bound(end_time, is_end=True)

    available_sources: set[str] = set()
    events: list[TimelineEvent] = []
    seen_keys: set[tuple[str, str, str, str]] = set()

    for r in rows:
        content = re.sub(r"\s+", " ", r["content"]).strip()
        ts_dt: datetime | None = None
        precision = "day"
        orig_raw = ""
        orig_tz = "UTC (assumed)"
        tz_assumed = True

        # Prefer full timestamp match in content (captures trailing timezone like UTC/IST/+05:30)
        for pat, prec in EVENT_DATE_PATTERNS:
            m = pat.search(content)
            if m:
                candidate = m.group(1).strip()
                parsed, parsed_prec, parsed_tz, parsed_assumed = _parse_dt(candidate)
                if parsed is not None:
                    ts_dt = parsed
                    precision = parsed_prec
                    orig_raw = candidate
                    orig_tz = parsed_tz
                    tz_assumed = parsed_assumed
                    break

        if ts_dt is None and r["timestamp_hint"]:
            candidate = r["timestamp_hint"].strip()
            parsed, parsed_prec, parsed_tz, parsed_assumed = _parse_dt(candidate)
            if parsed is not None:
                ts_dt = parsed
                precision = parsed_prec
                orig_raw = candidate
                orig_tz = parsed_tz
                tz_assumed = parsed_assumed

        if ts_dt is None:
            continue

        available_sources.add(r["source_filename"])

        iso_naive = ts_dt.replace(tzinfo=None).isoformat()
        iso_utc = ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        dedup_key = (r["case_id"], r["source_filename"], r["reference_label"], iso_utc)
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        ev_cat = _classify_category(content)

        # Apply filters
        if not include_date_only and precision == "day":
            continue
        if evidence_id and r["evidence_id"] != evidence_id:
            continue
        if source_filename and source_filename.lower() not in r["source_filename"].lower():
            continue
        if category and category.upper() != "ALL" and ev_cat != category.upper():
            continue
        if start_dt and ts_dt < start_dt:
            continue
        if end_dt and ts_dt > end_dt:
            continue

        entities = [lbl for _, lbl in extract_entities(content)][:5]
        summary = content if len(content) <= 260 else content[:260].rstrip() + "…"
        date_label = ts_dt.strftime("%Y-%m-%d")
        display_time = (
            ts_dt.strftime("%H:%M:%S UTC")
            if precision == "second"
            else (ts_dt.strftime("%H:%M UTC") if precision == "minute" else "Date Only")
        )

        events.append(
            TimelineEvent(
                id=str(uuid.uuid4()),
                case_id=r["case_id"],
                case_number=r["case_number"],
                timestamp=iso_naive,
                normalized_utc=iso_utc,
                original_timestamp=orig_raw,
                original_timezone=orig_tz,
                timezone_assumed=tz_assumed,
                date_label=date_label,
                display_time=display_time,
                precision=precision,
                evidence_id=r["evidence_id"],
                source_filename=r["source_filename"],
                file_type=r["file_type"],
                reference_label=r["reference_label"],
                page_number=r["page_number"],
                record_index=r["record_index"],
                summary=summary,
                entities=entities,
                category=ev_cat,
            )
        )

    events.sort(key=lambda e: e.normalized_utc)
    return TimelineResponse(
        case_id=case_id or "ALL",
        total_events=len(events),
        available_sources=sorted(available_sources),
        events=events,
    )
