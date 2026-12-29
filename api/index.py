import sys
import traceback
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _load_app() -> FastAPI:
    from app.database import init_db
    from app.demo import restore_demo_snapshot
    from app.main import app as forensiq_app

    restore_demo_snapshot()
    init_db()
    return forensiq_app


def _load_app_or_error() -> FastAPI:
    try:
        return _load_app()
    except Exception:
        # Full details go to the server log only, never to visitors.
        traceback.print_exc()
        error_app = FastAPI()

        @error_app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
        async def _boot_error(full_path: str) -> JSONResponse:
            return JSONResponse(status_code=500, content={"detail": "FORENSIQ backend failed to start"})

        return error_app


# Vercel only detects a FastAPI app that is assigned at module level.
app = _load_app_or_error()
