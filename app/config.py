import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

FIRECRAWL_API_KEY = os.getenv("FIRECRAWL_API_KEY", "").strip()
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()
# v1-API wurde abgeschaltet (HTTP 410) – Altwerte aus bestehenden .env
# (/v1) defensiv auf /v2 umbiegen, Default ist v2.
FIRECRAWL_API_URL = os.getenv("FIRECRAWL_API_URL", "https://api.firecrawl.dev/v2").rstrip("/")
if FIRECRAWL_API_URL.endswith("/v1"):
    FIRECRAWL_API_URL = FIRECRAWL_API_URL[:-2] + "v2"
TAVILY_API_URL = os.getenv("TAVILY_API_URL", "https://api.tavily.com").rstrip("/")
def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
CHECK_INTERVAL_MINUTES = max(5, _int_env("CHECK_INTERVAL_MINUTES", 15))
TIMEZONE = os.getenv("TZ", "Europe/Berlin")
DEMO_MODE = os.getenv("DEMO_MODE", "auto").strip().lower()
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "prices.db"
