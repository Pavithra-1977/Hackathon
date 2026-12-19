import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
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
    return {"status": "ok", "service": "FORENSIQ API"}
