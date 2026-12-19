import json
import sys
import traceback
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.database import init_db  # noqa: E402
    from app.main import app  # noqa: E402

    init_db()
except Exception as _boot_exc:
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    _boot_detail = str(_boot_exc)
    _boot_tb = traceback.format_exc()
    app = FastAPI()

    @app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    async def _boot_error(full_path: str):
        return JSONResponse(
            status_code=500,
            content={
                "error": "FORENSIQ serverless bootstrap failed",
                "detail": _boot_detail,
                "traceback": _boot_tb,
            },
        )
