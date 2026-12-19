from collections import Counter
import math
import re
import threading
from dataclasses import dataclass
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi

from app.config import EMBEDDING_MODEL_NAME

# Optional heavy semantic libraries
try:
    import faiss  # type: ignore
    from sentence_transformers import SentenceTransformer  # type: ignore

    _HAS_ST_FAISS = True
except Exception:
    faiss = None
    SentenceTransformer = None
    _HAS_ST_FAISS = False


class _LocalTfidfCosine:
    """Pure-NumPy sublinear TF-IDF (unigram + bigram) cosine similarity retriever."""

    def __init__(self, documents: list[str]) -> None:
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray = np.zeros(0, dtype=np.float32)
        self.doc_matrix: np.ndarray = np.zeros((0, 0), dtype=np.float32)
        self._fit(documents)

    def _ngrams(self, text: str) -> list[str]:
        toks = tokenize(text)
        feats = list(toks)
        if len(toks) >= 2:
            feats.extend(f"{toks[i]} {toks[i + 1]}" for i in range(len(toks) - 1))
        return feats

    def _fit(self, documents: list[str]) -> None:
        n_docs = len(documents)
        if n_docs == 0:
            return
        doc_feats = [self._ngrams(d) for d in documents]
        df: Counter[str] = Counter()
        for feats in doc_feats:
            for term in set(feats):
                df[term] += 1
        terms = sorted(df.keys())
        self.vocab = {t: i for i, t in enumerate(terms)}
        n_terms = len(terms)
        if n_terms == 0:
            return

        # Smooth IDF: log((1 + n) / (1 + df)) + 1
        self.idf = np.asarray(
            [math.log((1.0 + n_docs) / (1.0 + df[t])) + 1.0 for t in terms],
            dtype=np.float32,
        )
        mat = np.zeros((n_docs, n_terms), dtype=np.float32)
        for d_idx, feats in enumerate(doc_feats):
            tf = Counter(feats)
            for term, count in tf.items():
                col = self.vocab[term]
                mat[d_idx, col] = (1.0 + math.log(count)) * self.idf[col]
            norm = float(np.linalg.norm(mat[d_idx]))
            if norm > 0:
                mat[d_idx] /= norm
        self.doc_matrix = mat

    def scores(self, query: str) -> np.ndarray:
        n_docs = self.doc_matrix.shape[0]
        if n_docs == 0 or self.doc_matrix.shape[1] == 0:
            return np.zeros(n_docs, dtype=np.float32)
        q_feats = self._ngrams(query)
        if not q_feats:
            return np.zeros(n_docs, dtype=np.float32)
        q_vec = np.zeros(self.doc_matrix.shape[1], dtype=np.float32)
        tf = Counter(q_feats)
        for term, count in tf.items():
            col = self.vocab.get(term)
            if col is not None:
                q_vec[col] = (1.0 + math.log(count)) * self.idf[col]
        norm = float(np.linalg.norm(q_vec))
        if norm == 0.0:
            return np.zeros(n_docs, dtype=np.float32)
        q_vec /= norm
        sims = self.doc_matrix @ q_vec
        return np.maximum(0.0, sims.astype(np.float32))

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "into",
    "about", "that", "this", "these", "those", "it", "its", "or", "and", "but",
    "if", "then", "than", "so", "do", "does", "did", "have", "has", "had",
    "will", "would", "can", "could", "should", "may", "might", "must",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "me", "my", "we", "our", "you", "your", "they", "their", "them", "he",
    "she", "him", "her", "there", "here", "any", "all", "some", "tell",
    "show", "find", "list", "give", "please", "evidence", "file", "files",
    "case", "uploaded", "involved", "happened", "occurred", "did", "does",
}

TOKEN_RE = re.compile(r"[a-zA-Z0-9._:/@-]+")


def tokenize(text: str) -> list[str]:
    raw = TOKEN_RE.findall(text.lower())
    tokens: list[str] = []
    for tok in raw:
        tok = tok.strip(".,;:!?()[]{}'\"")
        if len(tok) < 2:
            continue
        if tok in STOPWORDS:
            continue
        tokens.append(tok)
    return tokens


_model_lock = threading.Lock()
_st_model: Any = None
_st_load_failed = False


def get_embedding_model() -> Any | None:
    global _st_model, _st_load_failed
    if not _HAS_ST_FAISS or _st_load_failed:
        return None
    if _st_model is not None:
        return _st_model
    with _model_lock:
        if _st_model is not None:
            return _st_model
        if _st_load_failed:
            return None
        try:
            _st_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
            return _st_model
        except Exception:
            _st_load_failed = True
            return None


@dataclass
class IndexedChunk:
    chunk_id: str
    evidence_id: str
    source_filename: str
    file_type: str
    reference_type: str
    reference_label: str
    page_number: int | None
    record_index: int | None
    content: str
    timestamp_hint: str | None
    is_exact_duplicate: bool
    sha256_prefix: str
    search_text: str


class CaseSearchIndex:
    def __init__(self, chunks: list[IndexedChunk]) -> None:
        self.chunks = chunks
        self.retrieval_mode = "empty"
        self.bm25: BM25Okapi | None = None
        self.tfidf: _LocalTfidfCosine | None = None
        self.faiss_index: Any = None
        self.model: Any = None

        if not chunks:
            return

        tokenized_docs = [tokenize(c.search_text) or ["__empty__"] for c in chunks]
        self.bm25 = BM25Okapi(tokenized_docs)

        # Build pure-NumPy TF-IDF matrix as reliable local vector fallback/companion
        texts = [c.search_text for c in chunks]
        try:
            self.tfidf = _LocalTfidfCosine(texts)
        except Exception:
            self.tfidf = None

        # Attempt Sentence-Transformers + FAISS dense index
        model = get_embedding_model()
        if model is not None and faiss is not None:
            try:
                embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
                emb = np.asarray(embeddings, dtype=np.float32)
                idx = faiss.IndexFlatIP(emb.shape[1])
                idx.add(emb)
                self.faiss_index = idx
                self.model = model
                self.retrieval_mode = "hybrid_st_faiss_bm25"
                return
            except Exception:
                pass

        self.retrieval_mode = "hybrid_bm25_tfidf"

    def search(
        self,
        query: str,
        top_k: int = 8,
        file_types: list[str] | None = None,
        include_duplicates: bool = True,
    ) -> tuple[str, list[dict[str, Any]]]:
        if not self.chunks or not query.strip():
            return self.retrieval_mode, []

        n = len(self.chunks)
        q_tokens = tokenize(query)

        # BM25 lexical scores
        if self.bm25 is not None and q_tokens:
            bm25_raw = np.asarray(self.bm25.get_scores(q_tokens), dtype=np.float32)
        else:
            bm25_raw = np.zeros(n, dtype=np.float32)

        # Semantic / vector cosine scores
        sem_raw = np.zeros(n, dtype=np.float32)
        if self.faiss_index is not None and self.model is not None:
            try:
                q_emb = np.asarray(
                    self.model.encode([query], normalize_embeddings=True, show_progress_bar=False),
                    dtype=np.float32,
                )
                sims, idxs = self.faiss_index.search(q_emb, n)
                for pos, doc_i in enumerate(idxs[0]):
                    if 0 <= doc_i < n:
                        sem_raw[doc_i] = max(0.0, float(sims[0][pos]))
            except Exception:
                sem_raw = np.zeros(n, dtype=np.float32)
        elif self.tfidf is not None:
            try:
                sem_raw = self.tfidf.scores(query)
            except Exception:
                sem_raw = np.zeros(n, dtype=np.float32)

        # Normalize BM25 to [0, 1]
        bm25_max = float(bm25_raw.max()) if n > 0 else 0.0
        bm25_norm = (bm25_raw / bm25_max) if bm25_max > 0 else np.zeros(n, dtype=np.float32)

        # Exact substring / entity boost for IPs, emails, filenames, hashes
        exact_boost = np.zeros(n, dtype=np.float32)
        q_lower = query.lower()
        key_entities = re.findall(
            r"(?:\b\d{1,3}(?:\.\d{1,3}){3}\b|[\w.+-]+@[\w-]+\.[\w.-]+|\b[a-f0-9]{12,64}\b)",
            q_lower,
        )
        for i, ch in enumerate(self.chunks):
            txt_l = ch.search_text.lower()
            if q_lower.strip() and len(q_lower.strip()) >= 5 and q_lower.strip() in txt_l:
                exact_boost[i] += 0.35
            for ent in key_entities:
                if ent in txt_l:
                    exact_boost[i] += 0.35

        # Reciprocal Rank Fusion (RRF) between BM25 and vector retrieval
        rrf_k = 60.0
        bm25_order = np.argsort(-bm25_raw)
        sem_order = np.argsort(-sem_raw)
        bm25_rank = np.empty(n, dtype=np.float32)
        sem_rank = np.empty(n, dtype=np.float32)
        for r, idx in enumerate(bm25_order):
            bm25_rank[idx] = r + 1
        for r, idx in enumerate(sem_order):
            sem_rank[idx] = r + 1

        rrf_scores = np.zeros(n, dtype=np.float32)
        for i in range(n):
            score = 0.0
            if bm25_raw[i] > 0:
                score += 1.0 / (rrf_k + bm25_rank[i])
            if sem_raw[i] > 0.01:
                score += 1.0 / (rrf_k + sem_rank[i])
            rrf_scores[i] = score

        max_possible_rrf = 2.0 / (rrf_k + 1.0)
        rrf_norm = rrf_scores / max_possible_rrf if max_possible_rrf > 0 else np.zeros(n, dtype=np.float32)

        # Combine weighted lexical + semantic + RRF + exact entity match
        combined = np.clip(
            0.35 * bm25_norm + 0.35 * sem_raw + 0.30 * rrf_norm + exact_boost,
            0.0,
            1.0,
        )

        # Apply filters and collect candidates
        allowed_types = {t.lower() for t in file_types} if file_types else None
        q_tok_set = set(q_tokens)

        candidates: list[dict[str, Any]] = []
        order = np.argsort(-combined)
        for idx in order:
            ch = self.chunks[int(idx)]
            if allowed_types and ch.file_type.lower() not in allowed_types:
                continue
            if not include_duplicates and ch.is_exact_duplicate:
                continue

            b_score = float(bm25_raw[idx])
            s_score = float(sem_raw[idx])
            c_score = float(combined[idx])

            # Skip totally irrelevant zero-signal chunks
            if b_score <= 0.0 and s_score <= 0.04 and float(exact_boost[idx]) <= 0.0:
                continue

            # Compute lexical token overlap ratio for strict grounding checks
            ch_tok_set = set(tokenize(ch.search_text))
            overlap = len(q_tok_set & ch_tok_set) / max(1, len(q_tok_set)) if q_tok_set else 0.0

            candidates.append(
                {
                    "chunk_id": ch.chunk_id,
                    "evidence_id": ch.evidence_id,
                    "source_filename": ch.source_filename,
                    "file_type": ch.file_type,
                    "reference_type": ch.reference_type,
                    "reference_label": ch.reference_label,
                    "page_number": ch.page_number,
                    "record_index": ch.record_index,
                    "content": ch.content,
                    "timestamp_hint": ch.timestamp_hint,
                    "is_exact_duplicate": ch.is_exact_duplicate,
                    "sha256_prefix": ch.sha256_prefix,
                    "score": round(c_score, 4),
                    "bm25_score": round(b_score, 4),
                    "semantic_score": round(s_score, 4),
                    "token_overlap": round(overlap, 4),
                }
            )
            if len(candidates) >= top_k:
                break

        return self.retrieval_mode, candidates


_cache_lock = threading.Lock()
_case_indices: dict[str, CaseSearchIndex] = {}


def invalidate_case_index(case_id: str) -> None:
    with _cache_lock:
        _case_indices.pop(case_id, None)


def get_or_build_case_index(conn: Any, case_id: str) -> CaseSearchIndex:
    with _cache_lock:
        cached = _case_indices.get(case_id)
        if cached is not None:
            return cached

    rows = conn.execute(
        """
        SELECT c.id, c.evidence_id, c.source_filename, e.file_type,
               c.reference_type, c.reference_label, c.page_number, c.record_index,
               c.content, c.timestamp_hint, e.is_exact_duplicate, e.sha256_hash
        FROM evidence_chunks c
        JOIN evidence_files e ON e.id = c.evidence_id
        WHERE c.case_id = ?
        ORDER BY c.source_filename ASC, c.chunk_index ASC
        """,
        (case_id,),
    ).fetchall()

    chunks = [
        IndexedChunk(
            chunk_id=r["id"],
            evidence_id=r["evidence_id"],
            source_filename=r["source_filename"],
            file_type=r["file_type"],
            reference_type=r["reference_type"],
            reference_label=r["reference_label"],
            page_number=r["page_number"],
            record_index=r["record_index"],
            content=r["content"],
            timestamp_hint=r["timestamp_hint"],
            is_exact_duplicate=bool(r["is_exact_duplicate"]),
            sha256_prefix=r["sha256_hash"][:16],
            search_text=f"{r['source_filename']} {r['reference_label']} {r['content']}",
        )
        for r in rows
    ]

    index = CaseSearchIndex(chunks)
    with _cache_lock:
        _case_indices[case_id] = index
    return index
