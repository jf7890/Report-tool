"""Unified launcher for ITM Report Studio.

Default bind: 0.0.0.0:3636 (configurable via .env, HOST/PORT env vars, or CLI flags).
"""
import argparse
import os
from pathlib import Path

import uvicorn


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def main():
    base_dir = Path(__file__).resolve().parent
    load_dotenv(base_dir / ".env")

    default_host = os.getenv("HOST", "0.0.0.0").strip() or "0.0.0.0"
    default_port = int(os.getenv("PORT", "3636").strip() or "3636")

    parser = argparse.ArgumentParser(description="ITM Unified Report Studio")
    parser.add_argument("--host", default=default_host, help="Bind IP (default: 0.0.0.0 or HOST in .env)")
    parser.add_argument("--port", type=int, default=default_port, help="Bind port (default: 3636 or PORT in .env)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
    args = parser.parse_args()

    print(f"Starting ITM Unified Report Studio at http://{args.host}:{args.port}")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
