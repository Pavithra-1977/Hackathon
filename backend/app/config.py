from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
_DEFAULT_STORAGE = Path("/tmp/forensiq_storage") if os.getenv("VERCEL") else (BASE_DIR / "storage")
STORAGE_DIR = Path(os.getenv("FORENSIQ_STORAGE_DIR", str(_DEFAULT_STORAGE)))
VAULT_DIR = STORAGE_DIR / "vault"
INDEX_DIR = STORAGE_DIR / "indices"
DB_PATH = Path(os.getenv("FORENSIQ_DB_PATH", str(STORAGE_DIR / "forensiq.db")))

MAX_UPLOAD_SIZE_BYTES = int(os.getenv("FORENSIQ_MAX_UPLOAD_MB", "50")) * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".txt",
    ".log",
    ".md",
    ".csv",
    ".json",
    ".docx",
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".webp",
    ".tiff",
    ".tif",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tiff", ".tif"}

PHASH_NEAR_DUPLICATE_THRESHOLD = int(os.getenv("FORENSIQ_PHASH_THRESHOLD", "10"))
EMBEDDING_MODEL_NAME = os.getenv("FORENSIQ_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
MIN_RELEVANCE_THRESHOLD = float(os.getenv("FORENSIQ_MIN_RELEVANCE", "0.22"))

for _dir in (STORAGE_DIR, VAULT_DIR, INDEX_DIR):
    _dir.mkdir(parents=True, exist_ok=True)
