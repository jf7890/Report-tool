"""Runtime configuration for the unified ITM Report Tool."""
import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_file(path: Path) -> None:
    """Minimal stdlib .env loader (does not overwrite already-set env vars)."""
    if not path.is_file():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv_file(BASE_DIR / ".env")

_raw_data_dir = os.getenv("DATA_DIR") or str(BASE_DIR / "data")
DATA_DIR = Path(_raw_data_dir)
if not DATA_DIR.is_absolute():
    DATA_DIR = (BASE_DIR / DATA_DIR).resolve()
else:
    DATA_DIR = DATA_DIR.resolve()

TICKET_DIR = DATA_DIR / "ticketlist"
WEEKLY_DIR = DATA_DIR / "weekly"
MONTHLY_DIR = DATA_DIR / "monthly"
QUARTERLY_DIR = DATA_DIR / "quarterly"
QUARTERLY_EXPORTS_DIR = QUARTERLY_DIR / "exports"
CONFIG_FILE = DATA_DIR / "config.json"

DEFAULT_COLUMNS = {
    "id": "ID",
    "customer": "Customer",
    "kind": "Kind",
    "action": "Action",
    "subject": "Subject",
    "created": "Created",
    "realtime": "Realtime (Hour)",
    "status": "Status",
    "plan": "Plan",
}

DEFAULT_CONFIG = {
    "technician": "Nguyễn Văn Nhân",
    "role": "IT Helpdesk Intern",
    "columns": dict(DEFAULT_COLUMNS),
}


def ensure_dirs() -> None:
    for d in (
        DATA_DIR,
        TICKET_DIR,
        WEEKLY_DIR,
        MONTHLY_DIR,
        QUARTERLY_DIR,
        QUARTERLY_EXPORTS_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    ensure_dirs()
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG_FILE.exists():
        try:
            stored = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            stored = {}
        cfg.update({k: v for k, v in stored.items() if k != "columns"})
        cfg["columns"].update(stored.get("columns") or {})
    return cfg


def save_config(cfg: dict) -> None:
    ensure_dirs()
    CONFIG_FILE.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def anthropic_key() -> str:
    return (os.getenv("ANTHROPIC_API_KEY") or "").strip()


def anthropic_model() -> str:
    return os.getenv("ANTHROPIC_MODEL") or "claude-sonnet-4-20250514"


def ai_enabled() -> bool:
    return bool(anthropic_key())
