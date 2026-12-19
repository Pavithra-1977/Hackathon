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
    _boot_tb = traceback.format_exc()

    async def app(scope, receive, send):  # type: ignore[no-redef]
        if scope["type"] != "http":
            return
        body = json.dumps(
            {
                "error": "FORENSIQ serverless bootstrap failed",
                "detail": str(_boot_exc),
                "traceback": _boot_tb,
            }
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 500,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body})
