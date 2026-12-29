import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Ensure `backend/` is importable even if Vercel invokes backend/app/main.py from repo root
_BACKEND_ROOT = str(Path(__file__).resolve().parent.parent)
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.demo import is_temporary_storage
from app.routers import analysis, cases, duplicates, evidence, integrity, query


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="FORENSIQ API",
    description="Intelligent Digital Evidence Analysis & Investigation Platform (FOR06 + FOR05)",
    version="1.1.0",
    lifespan=lifespan,
)

_extra_origins = [o.strip() for o in os.getenv("FORENSIQ_CORS_ORIGINS", "").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        *_extra_origins,
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(cases.router)
app.include_router(evidence.router)
app.include_router(integrity.router)
app.include_router(duplicates.router)
app.include_router(query.router)
app.include_router(analysis.router)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "FORENSIQ API",
        "storage": "temporary" if is_temporary_storage() else "persistent",
    }
