"""Unified launcher for ITM Report Studio.

Default bind: 0.0.0.0:3636 (configurable via .env, HOST/PORT env vars, or CLI flags).
"""
import argparse
import os
import socket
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


def detect_lan_ips() -> list[str]:
    ips: list[str] = []
    # Primary outbound interface IP (does not send packets)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass
    # Fallback: hostname resolution
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith(("127.", "169.254.")) and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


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

    print(f"Starting ITM Unified Report Studio (binding on {args.host}:{args.port})")
    if args.host in ("0.0.0.0", "::"):
        print(f"  Local:   http://127.0.0.1:{args.port}")
        for ip in detect_lan_ips():
            print(f"  Network: http://{ip}:{args.port}")
    else:
        print(f"  URL:     http://{args.host}:{args.port}")

    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
