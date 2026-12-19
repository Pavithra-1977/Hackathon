import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import IMAGE_EXTENSIONS

TIMESTAMP_PATTERNS = [
    re.compile(r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)\b"),
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
    re.compile(r"\b(\d{2}/\d{2}/\d{4}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?)\b"),
    re.compile(
        r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}(?:\s+\d{1,2}:\d{2}(?:\s*[APMapm]{2})?)?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(\d{4}:\d{2}:\d{2}\s+\d{2}:\d{2}:\d{2})\b"),
]


@dataclass
class ParsedChunk:
    reference_type: str  # page | record | lines | paragraph | table | image_metadata
    reference_label: str
    content: str
    page_number: int | None = None
    record_index: int | None = None
    timestamp_hint: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParseResult:
    file_type: str
    page_or_record_count: int
    chunks: list[ParsedChunk]
    metadata: dict[str, Any] = field(default_factory=dict)
    phash: str | None = None
    dhash: str | None = None
    image_width: int | None = None
    image_height: int | None = None


def extract_first_timestamp(text: str) -> str | None:
    if not text:
        return None
    for pat in TIMESTAMP_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(1).strip()
    return None


def classify_file_type(ext: str) -> str:
    ext = ext.lower()
    if ext == ".pdf":
        return "pdf"
    if ext in {".txt", ".log", ".md"}:
        return "text"
    if ext == ".csv":
        return "csv"
    if ext == ".json":
        return "json"
    if ext == ".docx":
        return "docx"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    return "other"


def _split_long_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]
    parts: list[str] = []
    start = 0
    while start < len(clean):
        end = min(start + max_chars, len(clean))
        if end < len(clean):
            # Try to break at sentence or word boundary
            boundary = max(clean.rfind(". ", start, end), clean.rfind("; ", start, end))
            if boundary > start + max_chars // 2:
                end = boundary + 1
            else:
                space = clean.rfind(" ", start, end)
                if space > start + max_chars // 2:
                    end = space
        piece = clean[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= len(clean):
            break
        start = max(end - overlap, start + 1)
    return parts


def parse_evidence_file(stored_path: Path, ext: str, original_filename: str) -> ParseResult:
    ext = ext.lower()
    if ext == ".pdf":
        return _parse_pdf(stored_path)
    if ext in {".txt", ".log", ".md"}:
        return _parse_text(stored_path, ext)
    if ext == ".csv":
        return _parse_csv(stored_path)
    if ext == ".json":
        return _parse_json(stored_path)
    if ext == ".docx":
        return _parse_docx(stored_path)
    if ext in IMAGE_EXTENSIONS:
        return _parse_image(stored_path, original_filename)
    raise ValueError(f"Unsupported file extension: {ext}")


def _parse_pdf(path: Path) -> ParseResult:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    chunks: list[ParsedChunk] = []
    meta: dict[str, Any] = {
        "page_count": len(reader.pages),
    }
    if reader.metadata:
        for k in ("/Author", "/Creator", "/Producer", "/Title", "/Subject", "/CreationDate", "/ModDate"):
            val = reader.metadata.get(k)
            if val:
                meta[k.lstrip("/").lower()] = str(val)

    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        text = raw_text.strip()
        if not text:
            chunks.append(
                ParsedChunk(
                    reference_type="page",
                    reference_label=f"Page {idx}",
                    page_number=idx,
                    content=f"[Page {idx} contains no extractable text; may be scanned image content]",
                    metadata={"empty_text": True},
                )
            )
            continue
        subparts = _split_long_text(text, max_chars=950, overlap=140)
        for s_idx, part in enumerate(subparts, start=1):
            label = f"Page {idx}" if len(subparts) == 1 else f"Page {idx} (Part {s_idx}/{len(subparts)})"
            chunks.append(
                ParsedChunk(
                    reference_type="page",
                    reference_label=label,
                    page_number=idx,
                    record_index=s_idx if len(subparts) > 1 else None,
                    content=part,
                    timestamp_hint=extract_first_timestamp(part),
                )
            )

    return ParseResult(
        file_type="pdf",
        page_or_record_count=len(reader.pages),
        chunks=chunks,
        metadata=meta,
    )


def _decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _parse_text(path: Path, ext: str) -> ParseResult:
    raw = _decode_bytes(path.read_bytes())
    lines = raw.splitlines()
    chunks: list[ParsedChunk] = []

    non_empty_lines = [(i + 1, line.strip()) for i, line in enumerate(lines) if line.strip()]
    if not non_empty_lines:
        return ParseResult(
            file_type="text",
            page_or_record_count=0,
            chunks=[],
            metadata={"line_count": len(lines)},
        )

    # Check if structured log lines (most start with timestamp or [INFO]/[WARN])
    ts_line_count = sum(1 for _, ln in non_empty_lines[:30] if extract_first_timestamp(ln))
    is_log = ext == ".log" or (len(non_empty_lines) >= 3 and ts_line_count >= max(2, len(non_empty_lines[:30]) // 2))

    if is_log:
        for line_no, line in non_empty_lines:
            chunks.append(
                ParsedChunk(
                    reference_type="lines",
                    reference_label=f"Line {line_no}",
                    record_index=line_no,
                    content=line,
                    timestamp_hint=extract_first_timestamp(line),
                )
            )
    else:
        # Group into readable paragraph/window chunks while preserving exact line spans
        buffer: list[str] = []
        start_line = non_empty_lines[0][0]
        last_line = start_line
        cur_len = 0
        for line_no, line in non_empty_lines:
            if buffer and (cur_len + len(line) > 850 or line_no - last_line > 2):
                content = " ".join(buffer).strip()
                label = f"Line {start_line}" if start_line == last_line else f"Lines {start_line}-{last_line}"
                chunks.append(
                    ParsedChunk(
                        reference_type="lines",
                        reference_label=label,
                        record_index=start_line,
                        content=content,
                        timestamp_hint=extract_first_timestamp(content),
                        metadata={"start_line": start_line, "end_line": last_line},
                    )
                )
                buffer = []
                start_line = line_no
                cur_len = 0
            buffer.append(line)
            last_line = line_no
            cur_len += len(line) + 1

        if buffer:
            content = " ".join(buffer).strip()
            label = f"Line {start_line}" if start_line == last_line else f"Lines {start_line}-{last_line}"
            chunks.append(
                ParsedChunk(
                    reference_type="lines",
                    reference_label=label,
                    record_index=start_line,
                    content=content,
                    timestamp_hint=extract_first_timestamp(content),
                    metadata={"start_line": start_line, "end_line": last_line},
                )
            )

    return ParseResult(
        file_type="text",
        page_or_record_count=len(non_empty_lines),
        chunks=chunks,
        metadata={"line_count": len(lines), "is_log": is_log},
    )


def _parse_csv(path: Path) -> ParseResult:
    raw = _decode_bytes(path.read_bytes())
    sample = raw[:4096]
    dialect = csv.excel
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        pass

    reader = csv.DictReader(io.StringIO(raw), dialect=dialect)
    headers = [h.strip() if h else f"col_{i}" for i, h in enumerate(reader.fieldnames or [])]
    chunks: list[ParsedChunk] = []

    row_count = 0
    for idx, row in enumerate(reader, start=1):
        row_count += 1
        kv_pairs: list[str] = []
        row_dict: dict[str, str] = {}
        ts_hint: str | None = None
        for k, v in row.items():
            key = (k or "").strip()
            val = (v or "").strip()
            if not key and not val:
                continue
            row_dict[key] = val
            kv_pairs.append(f"{key}: {val}")
            if not ts_hint and any(tok in key.lower() for tok in ("time", "date", "ts", "created", "logged")):
                ts_hint = extract_first_timestamp(val) or (val if val else None)
        if not kv_pairs:
            continue
        content = " | ".join(kv_pairs)
        if not ts_hint:
            ts_hint = extract_first_timestamp(content)
        chunks.append(
            ParsedChunk(
                reference_type="record",
                reference_label=f"Row {idx}",
                record_index=idx,
                content=content,
                timestamp_hint=ts_hint,
                metadata={"row": row_dict},
            )
        )

    return ParseResult(
        file_type="csv",
        page_or_record_count=row_count,
        chunks=chunks,
        metadata={"headers": headers, "row_count": row_count},
    )


def _flatten_json_obj(obj: Any, prefix: str = "") -> list[str]:
    items: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            full_key = f"{prefix}.{k}" if prefix else str(k)
            items.extend(_flatten_json_obj(v, full_key))
    elif isinstance(obj, list):
        if all(not isinstance(x, (dict, list)) for x in obj):
            items.append(f"{prefix}: {', '.join(str(x) for x in obj)}")
        else:
            for i, x in enumerate(obj):
                items.extend(_flatten_json_obj(x, f"{prefix}[{i}]"))
    else:
        items.append(f"{prefix}: {obj}")
    return items


def _find_record_ts(obj: Any) -> str | None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if any(tok in k.lower() for tok in ("time", "date", "ts", "created", "timestamp")):
                if isinstance(v, str) and v.strip():
                    return extract_first_timestamp(v) or v.strip()
    return None


def _parse_json(path: Path) -> ParseResult:
    raw = _decode_bytes(path.read_bytes())
    data = json.loads(raw)
    chunks: list[ParsedChunk] = []
    record_count = 0
    meta: dict[str, Any] = {"root_type": type(data).__name__}

    if isinstance(data, list):
        record_count = len(data)
        for idx, item in enumerate(data, start=1):
            flat = " | ".join(_flatten_json_obj(item))
            ts_hint = _find_record_ts(item) or extract_first_timestamp(flat)
            chunks.append(
                ParsedChunk(
                    reference_type="record",
                    reference_label=f"Record {idx}",
                    record_index=idx,
                    content=flat,
                    timestamp_hint=ts_hint,
                    metadata={"raw": item} if isinstance(item, dict) else {},
                )
            )
    elif isinstance(data, dict):
        # Detect if there is a top-level list of records (e.g., {"records": [...], "events": [...]})
        list_keys = [k for k, v in data.items() if isinstance(v, list) and len(v) > 0 and isinstance(v[0], dict)]
        if list_keys:
            scalar_header = {k: v for k, v in data.items() if not isinstance(v, (list, dict))}
            if scalar_header:
                header_text = " | ".join(f"{k}: {v}" for k, v in scalar_header.items())
                chunks.append(
                    ParsedChunk(
                        reference_type="record",
                        reference_label="Header",
                        record_index=0,
                        content=header_text,
                        timestamp_hint=extract_first_timestamp(header_text),
                    )
                )
            meta["keys"] = list(data.keys())
            for lk in list_keys:
                arr = data[lk]
                for idx, item in enumerate(arr, start=1):
                    record_count += 1
                    flat = " | ".join(_flatten_json_obj(item))
                    ts_hint = _find_record_ts(item) or extract_first_timestamp(flat)
                    chunks.append(
                        ParsedChunk(
                            reference_type="record",
                            reference_label=f"{lk}[{idx}]",
                            record_index=record_count,
                            content=flat,
                            timestamp_hint=ts_hint,
                            metadata={"section": lk, "raw": item},
                        )
                    )
        else:
            record_count = 1
            meta["keys"] = list(data.keys())
            flat_items = _flatten_json_obj(data)
            joined = " | ".join(flat_items)
            for s_idx, part in enumerate(_split_long_text(joined, max_chars=900, overlap=100), start=1):
                chunks.append(
                    ParsedChunk(
                        reference_type="record",
                        reference_label=f"Object Part {s_idx}",
                        record_index=s_idx,
                        content=part,
                        timestamp_hint=_find_record_ts(data) or extract_first_timestamp(part),
                    )
                )
    else:
        record_count = 1
        content = str(data)
        chunks.append(
            ParsedChunk(
                reference_type="record",
                reference_label="Value 1",
                record_index=1,
                content=content,
                timestamp_hint=extract_first_timestamp(content),
            )
        )

    return ParseResult(
        file_type="json",
        page_or_record_count=record_count,
        chunks=chunks,
        metadata=meta,
    )


def _parse_docx(path: Path) -> ParseResult:
    from docx import Document

    doc = Document(str(path))
    chunks: list[ParsedChunk] = []
    para_count = 0
    table_count = 0

    buffer: list[str] = []
    buf_start = 1
    buf_end = 1
    cur_len = 0

    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        para_count += 1
        if buffer and (cur_len + len(txt) > 850 or (p.style and "Heading" in (p.style.name or ""))):
            content = " ".join(buffer)
            label = f"Paragraph {buf_start}" if buf_start == buf_end else f"Paragraphs {buf_start}-{buf_end}"
            chunks.append(
                ParsedChunk(
                    reference_type="paragraph",
                    reference_label=label,
                    record_index=buf_start,
                    content=content,
                    timestamp_hint=extract_first_timestamp(content),
                )
            )
            buffer = []
            buf_start = para_count
            cur_len = 0
        if not buffer:
            buf_start = para_count
        buffer.append(txt)
        buf_end = para_count
        cur_len += len(txt) + 1

    if buffer:
        content = " ".join(buffer)
        label = f"Paragraph {buf_start}" if buf_start == buf_end else f"Paragraphs {buf_start}-{buf_end}"
        chunks.append(
            ParsedChunk(
                reference_type="paragraph",
                reference_label=label,
                record_index=buf_start,
                content=content,
                timestamp_hint=extract_first_timestamp(content),
            )
        )

    for t_idx, table in enumerate(doc.tables, start=1):
        table_count += 1
        headers = [cell.text.strip() for cell in table.rows[0].cells] if table.rows else []
        for r_idx, row in enumerate(table.rows[1:] if len(table.rows) > 1 else table.rows, start=1):
            vals = [cell.text.strip() for cell in row.cells]
            if not any(vals):
                continue
            if headers and len(table.rows) > 1:
                row_text = " | ".join(f"{h}: {v}" for h, v in zip(headers, vals) if h or v)
            else:
                row_text = " | ".join(v for v in vals if v)
            chunks.append(
                ParsedChunk(
                    reference_type="table",
                    reference_label=f"Table {t_idx}, Row {r_idx}",
                    record_index=r_idx,
                    content=row_text,
                    timestamp_hint=extract_first_timestamp(row_text),
                )
            )

    meta: dict[str, Any] = {
        "paragraph_count": para_count,
        "table_count": table_count,
    }
    props = doc.core_properties
    if props:
        if props.author:
            meta["author"] = props.author
        if props.title:
            meta["title"] = props.title
        if props.created:
            meta["created"] = props.created.isoformat()
        if props.modified:
            meta["modified"] = props.modified.isoformat()

    return ParseResult(
        file_type="docx",
        page_or_record_count=para_count + table_count,
        chunks=chunks,
        metadata=meta,
    )


def _safe_exif_value(val: Any) -> str | int | float | None:
    if isinstance(val, (str, int, float)):
        return val
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="ignore").strip("\x00").strip()[:200]
    if isinstance(val, (tuple, list)):
        return str(val)[:200]
    try:
        return str(val)[:200]
    except Exception:
        return None


def _parse_image(path: Path, original_filename: str) -> ParseResult:
    from PIL import Image, ExifTags
    from app.services.imghash import compute_ahash_hex, compute_dhash_hex, compute_phash_hex

    with Image.open(str(path)) as img:
        width, height = img.size
        img_format = img.format or path.suffix.lstrip(".").upper()
        mode = img.mode

        # Compute perceptual hashes on RGB representation
        phash_val = compute_phash_hex(img)
        dhash_val = compute_dhash_hex(img)
        ahash_val = compute_ahash_hex(img)

        exif_data: dict[str, Any] = {}
        try:
            raw_exif = img.getexif()
            if raw_exif:
                for tag_id, value in raw_exif.items():
                    tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                    if tag_name in {"MakerNote", "UserComment"} and isinstance(value, bytes) and len(value) > 200:
                        continue
                    safe_val = _safe_exif_value(value)
                    if safe_val is not None and str(safe_val).strip():
                        exif_data[tag_name] = safe_val
        except Exception:
            pass

    meta: dict[str, Any] = {
        "format": img_format,
        "mode": mode,
        "width": width,
        "height": height,
        "phash": phash_val,
        "dhash": dhash_val,
        "ahash": ahash_val,
        "exif": exif_data,
        "ocr_status": "not_installed",
    }

    desc_parts = [
        f"Image evidence file: {original_filename}",
        f"Format: {img_format}",
        f"Dimensions: {width}x{height}px",
        f"Color mode: {mode}",
        f"Perceptual hash (pHash): {phash_val}",
        f"Difference hash (dHash): {dhash_val}",
    ]
    for k in ("DateTime", "DateTimeOriginal", "Make", "Model", "Software", "Artist", "ImageDescription"):
        if k in exif_data:
            desc_parts.append(f"EXIF {k}: {exif_data[k]}")

    content = " | ".join(desc_parts)
    ts_hint = (
        str(exif_data.get("DateTimeOriginal") or exif_data.get("DateTime") or "") or extract_first_timestamp(content)
    )
    chunks = [
        ParsedChunk(
            reference_type="image_metadata",
            reference_label="Image Metadata & EXIF",
            record_index=1,
            content=content,
            timestamp_hint=ts_hint or None,
            metadata={"exif": exif_data, "width": width, "height": height},
        )
    ]

    return ParseResult(
        file_type="image",
        page_or_record_count=1,
        chunks=chunks,
        metadata=meta,
        phash=phash_val,
        dhash=dhash_val,
        image_width=width,
        image_height=height,
    )
