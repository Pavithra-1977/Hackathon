import json
import os
import re
import uuid
from typing import Any

import httpx

from app.config import MIN_RELEVANCE_THRESHOLD
from app.schemas import AskResponse, Citation
from app.services.preservation import log_custody, utc_now_iso
from app.services.retrieval import get_or_build_case_index, tokenize

SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\s*\|\s*")
IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _extract_best_excerpt(content: str, query_tokens: set[str], max_len: int = 340) -> str:
    clean = re.sub(r"\s+", " ", content).strip()
    if len(clean) <= max_len:
        return clean
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", clean) if p.strip()]
    if not parts:
        return clean[:max_len].rstrip() + "…"

    best_idx = 0
    best_score = -1.0
    for i, part in enumerate(parts):
        toks = set(tokenize(part))
        score = len(toks & query_tokens) + (0.2 if re.search(r"\d{4}-\d{2}-\d{2}", part) else 0.0)
        if score > best_score:
            best_score = score
            best_idx = i

    excerpt = parts[best_idx]
    if best_idx + 1 < len(parts) and len(excerpt) + len(parts[best_idx + 1]) + 1 <= max_len:
        excerpt = f"{excerpt} {parts[best_idx + 1]}"
    if len(excerpt) > max_len:
        excerpt = excerpt[:max_len].rstrip() + "…"
    return excerpt


def _validate_citations_against_db(conn: Any, case_id: str, hits: list[dict[str, Any]], q_tokens: set[str]) -> list[Citation]:
    citations: list[Citation] = []
    seen_chunks: set[str] = set()

    for hit in hits:
        cid = hit["chunk_id"]
        if cid in seen_chunks:
            continue
        row = conn.execute(
            """
            SELECT c.id, c.evidence_id, c.source_filename, c.reference_type, c.reference_label,
                   c.page_number, c.record_index, c.content, e.file_type, e.sha256_hash
            FROM evidence_chunks c
            JOIN evidence_files e ON e.id = c.evidence_id
            WHERE c.id = ? AND c.case_id = ?
            """,
            (cid, case_id),
        ).fetchone()
        if not row:
            # Never emit unverified or fabricated citations
            continue
        seen_chunks.add(cid)
        label_num = len(citations) + 1
        citations.append(
            Citation(
                citation_id=f"C{label_num}",
                chunk_id=row["id"],
                evidence_id=row["evidence_id"],
                source_filename=row["source_filename"],
                file_type=row["file_type"],
                reference_type=row["reference_type"],
                reference_label=row["reference_label"],
                page_number=row["page_number"],
                record_index=row["record_index"],
                excerpt=_extract_best_excerpt(row["content"], q_tokens),
                relevance_score=round(float(hit["score"]), 3),
                sha256_prefix=row["sha256_hash"][:16],
                verified=True,
            )
        )
    return citations


def _synthesize_with_openai_if_configured(question: str, citations: list[Citation]) -> str | None:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    context_lines = [
        f"[{c.citation_id}] {c.source_filename} ({c.reference_label}): {c.excerpt}"
        for c in citations
    ]
    prompt = (
        "You are FORENSIQ, a strict digital forensics investigation assistant.\n"
        "Answer the investigator's question using ONLY the evidence excerpts below.\n"
        "Cite every factual claim inline using exact tags like [C1], [C2].\n"
        "If the excerpts do not contain enough evidence to answer, respond exactly: "
        "'Insufficient evidence in the uploaded case files to answer this question.'\n\n"
        f"Evidence Excerpts:\n" + "\n".join(context_lines) + f"\n\nQuestion: {question}"
    )

    try:
        resp = httpx.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
            },
            timeout=20.0,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        text = data["choices"][0]["message"]["content"].strip()
        # Strip any hallucinated citation tags that aren't in our verified set
        valid_ids = {c.citation_id for c in citations}

        def _check_tag(m: re.Match[str]) -> str:
            return m.group(0) if m.group(1) in valid_ids else ""

        return re.sub(r"\[(C\d+)\]", _check_tag, text).strip()
    except Exception:
        return None


def _synthesize_extractive_answer(question: str, citations: list[Citation]) -> str:
    q_lower = question.lower()
    q_tokens = set(tokenize(question))

    asks_when = any(w in q_lower for w in ("when", "time", "date", "timeline", "chronolog"))
    asks_who = any(w in q_lower for w in ("who", "user", "suspect", "person", "account", "employee", "email"))
    asks_ip = any(w in q_lower for w in ("ip", "address", "host", "network", "server", "destination", "endpoint"))
    asks_qty = any(w in q_lower for w in ("how much", "how many", "size", "volume", "bytes", "gb", "mb", "amount"))

    findings: list[str] = []
    seen_norm: set[str] = set()

    for c in citations[:5]:
        norm = re.sub(r"\W+", " ", c.excerpt.lower()).strip()
        if norm in seen_norm:
            continue
        seen_norm.add(norm)

        excerpt = c.excerpt.strip()
        # Highlight key intent signal cleanly
        cue = ""
        if asks_when:
            ts_m = re.search(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?Z?)?", excerpt)
            if ts_m:
                cue = f"Recorded at **{ts_m.group(0)}** — "
        elif asks_ip:
            ips = IP_RE.findall(excerpt)
            if ips:
                cue = f"Associated IP(s): **{', '.join(dict.fromkeys(ips))}** — "
        elif asks_who:
            emails = EMAIL_RE.findall(excerpt)
            if emails:
                cue = f"Account/Email: **{', '.join(dict.fromkeys(emails))}** — "
        elif asks_qty:
            qty_m = re.search(r"\b\d+(?:\.\d+)?\s*(?:GB|MB|KB|TB|bytes|files|records|rows|hours|minutes|USD|\$)\b", excerpt, re.IGNORECASE)
            if qty_m:
                cue = f"Observed figure: **{qty_m.group(0)}** — "

        # Skip very low token-overlap trailing citations unless we have fewer than 2 findings
        c_toks = set(tokenize(excerpt))
        overlap = len(q_tokens & c_toks)
        if len(findings) >= 2 and overlap == 0 and c.relevance_score < 0.35:
            continue

        findings.append(f"• {cue}{excerpt} [{c.citation_id}]")

    if not findings:
        top = citations[0]
        findings.append(f"• {top.excerpt} [{top.citation_id}]")

    header = f"Based on **{len(citations)} verified evidence reference(s)** across the uploaded case files, the relevant findings are:"
    return header + "\n\n" + "\n".join(findings)


def _check_contradictions_for_citations(conn: Any, case_id: str, citations: list[Citation]) -> list[str]:
    try:
        from app.services.correlation import detect_contradictions

        contras = detect_contradictions(conn, case_id)
        cited_files = {c.source_filename for c in citations}
        notes: list[str] = []
        for item in contras:
            fa = str(item["evidence_a"].get("source_filename", ""))
            fb = str(item["evidence_b"].get("source_filename", ""))
            if fa in cited_files or fb in cited_files:
                notes.append(f"[{item['severity']}] {item['summary']}")
        return notes[:3]
    except Exception:
        return []


def answer_question(
    conn: Any,
    case_id: str,
    question: str,
    top_k: int = 6,
    include_duplicates: bool = False,
) -> AskResponse:
    index = get_or_build_case_index(conn, case_id)
    now = utc_now_iso()
    query_id = str(uuid.uuid4())

    if not index.chunks:
        answer = "Insufficient evidence: no parsed evidence files exist in this case yet. Please upload evidence files before querying."
        conn.execute(
            """
            INSERT INTO query_history (id, case_id, question, answer, sufficient_evidence, confidence_score, retrieval_mode, citations_json, created_at)
            VALUES (?, ?, ?, ?, 0, 0.0, 'empty', '[]', ?)
            """,
            (query_id, case_id, question.strip(), answer, now),
        )
        return AskResponse(
            query_id=query_id,
            case_id=case_id,
            question=question.strip(),
            answer=answer,
            sufficient_evidence=False,
            confidence_score=0.0,
            retrieval_mode="empty",
            citations=[],
            contradiction_notes=[],
            created_at=now,
        )

    retrieval_mode, hits = index.search(
        query=question,
        top_k=top_k,
        include_duplicates=include_duplicates,
    )

    q_tokens = set(tokenize(question))
    q_ips = set(IP_RE.findall(question))
    q_emails = {e.lower() for e in EMAIL_RE.findall(question)}

    sufficient = False
    confidence = 0.0

    if hits:
        top = hits[0]
        top_score = float(top["score"])
        top_overlap = float(top["token_overlap"])
        max_overlap = max(float(h["token_overlap"]) for h in hits)
        combined_text = " ".join(h["content"].lower() for h in hits)

        # If the investigator asks about a specific IP/email that never appears in evidence, refuse!
        specific_entity_missing = False
        for ip in q_ips:
            if ip not in combined_text:
                specific_entity_missing = True
        for em in q_emails:
            if em not in combined_text:
                specific_entity_missing = True

        if not specific_entity_missing and (
            (top_score >= MIN_RELEVANCE_THRESHOLD and max_overlap >= 0.16)
            or (top["semantic_score"] >= 0.48)
            or (top_score >= 0.42)
        ):
            sufficient = True
            confidence = round(min(0.98, max(0.25, 0.55 * top_score + 0.45 * max_overlap)), 2)

    if not sufficient:
        answer = (
            "Insufficient evidence in the uploaded case files to answer this question reliably. "
            "No sufficiently relevant records or matching entities were found above the grounding threshold."
        )
        conn.execute(
            """
            INSERT INTO query_history (id, case_id, question, answer, sufficient_evidence, confidence_score, retrieval_mode, citations_json, created_at)
            VALUES (?, ?, ?, ?, 0, 0.0, ?, '[]', ?)
            """,
            (query_id, case_id, question.strip(), answer, retrieval_mode, now),
        )
        log_custody(
            conn,
            case_id,
            "QUERY_EXECUTED",
            f"ForensicQuery returned INSUFFICIENT EVIDENCE for: '{question.strip()[:120]}'",
        )
        return AskResponse(
            query_id=query_id,
            case_id=case_id,
            question=question.strip(),
            answer=answer,
            sufficient_evidence=False,
            confidence_score=0.0,
            retrieval_mode=retrieval_mode,
            citations=[],
            contradiction_notes=[],
            created_at=now,
        )

    # Filter out very weak trailing hits
    strong_hits = [h for h in hits if h["score"] >= max(0.12, hits[0]["score"] * 0.42)]
    citations = _validate_citations_against_db(conn, case_id, strong_hits, q_tokens)

    if not citations:
        answer = "Insufficient evidence: candidate records could not be verified against the preserved evidence store."
        return AskResponse(
            query_id=query_id,
            case_id=case_id,
            question=question.strip(),
            answer=answer,
            sufficient_evidence=False,
            confidence_score=0.0,
            retrieval_mode=retrieval_mode,
            citations=[],
            contradiction_notes=[],
            created_at=now,
        )

    llm_answer = _synthesize_with_openai_if_configured(question, citations)
    if llm_answer:
        answer = llm_answer
        if "insufficient evidence" in llm_answer.lower():
            sufficient = False
            confidence = 0.0
        else:
            retrieval_mode = f"{retrieval_mode}+llm"
    else:
        answer = _synthesize_extractive_answer(question, citations)

    contradiction_notes = _check_contradictions_for_citations(conn, case_id, citations)

    conn.execute(
        """
        INSERT INTO query_history (id, case_id, question, answer, sufficient_evidence, confidence_score, retrieval_mode, citations_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            query_id,
            case_id,
            question.strip(),
            answer,
            int(sufficient),
            confidence,
            retrieval_mode,
            json.dumps([c.model_dump() for c in citations]),
            now,
        ),
    )
    log_custody(
        conn,
        case_id,
        "QUERY_EXECUTED",
        f"ForensicQuery answered with {len(citations)} verified citation(s): '{question.strip()[:120]}'",
    )

    return AskResponse(
        query_id=query_id,
        case_id=case_id,
        question=question.strip(),
        answer=answer,
        sufficient_evidence=sufficient,
        confidence_score=confidence,
        retrieval_mode=retrieval_mode,
        citations=citations,
        contradiction_notes=contradiction_notes,
        created_at=now,
    )
