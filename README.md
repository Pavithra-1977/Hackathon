# FORENSIQ — Intelligent Digital Evidence Analysis & Investigation Platform

A real, working digital forensics investigation platform built for:
- **FOR06 – ForensicQuery**: Ask questions across multi-format evidence with DB-verified citations and strict insufficient-evidence refusal.
- **FOR05 – Evidence Duplicate & Near-Duplicate Detection**: Exact duplicate detection via SHA-256 and near-duplicate image detection via perceptual hashing (`pHash` / `dHash`).

## Features
1. **Case Management & Chain of Custody** — Isolated investigation workspaces with automatic audit logging.
2. **Evidence Preservation Vault** — Upload PDF, TXT/LOG/MD, CSV, JSON, DOCX, and images (PNG, JPG, BMP, WEBP, TIFF). Originals are SHA-256 hashed, stored read-only on disk, never modified or deleted, and verifiable anytime.
3. **Duplicate & Near-Duplicate Detection (FOR05)** — Detects exact SHA-256 duplicates across all file types and visually similar/resized/recompressed/annotated images using `imagehash` perceptual hashing with adjustable Hamming distance threshold.
4. **ForensicQuery AI Assistant (FOR06)** — Hybrid retrieval (`Sentence-Transformers` + `FAISS` + `BM25` with RRF, transparently falling back to `BM25 + TF-IDF Cosine` if heavy ML weights are not installed) with optional OpenAI-compatible LLM synthesis (`OPENAI_API_KEY`). Every citation is verified against SQLite (`source_filename`, page/row/line/paragraph reference, SHA-256 prefix). Refuses to answer when evidence is insufficient.
5. **Entity Correlation & Contradiction Detection** — Extracts people, IP addresses, emails, domains, and devices; builds a `NetworkX` co-occurrence graph; detects cross-evidence alibi/timestamp/IP conflicts.
6. **Chronological Timeline** — Extracts and normalizes timestamps across non-duplicate evidence files into a filterable timeline.

## Quick Start

### 1. Backend (FastAPI + SQLite)
```powershell
cd backend
.\.venv\Scripts\activate
python -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + TypeScript + Vite)
```powershell
cd frontend
npm.cmd run dev
```
Open http://localhost:5173 in your browser.

### 3. Generate Synthetic Forensic Dataset
```powershell
cd backend
.\.venv\Scripts\python.exe ..\sample_evidence\generate_dataset.py
```
Upload the files from `sample_evidence/generated/` into a case to test exact duplicates, near-duplicate images, multi-format citations, contradiction detection, and the chronological timeline.

### 4. Run Automated Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
