#!/usr/bin/env bash
# Ubuntu Server Deploy Script — ITM Unified Report Studio
# Steps:
#   1. Check Python 3 (>= 3.10) and the venv module
#   2. Create or verify the .venv virtual environment
#   3. Check packages in requirements.txt and install any missing ones
#   4. Check PDF renderer (Chrome/Chromium or Playwright Chromium)
#   5. Create .env (if missing) and start the web app on HOST:PORT (default 0.0.0.0:3636)
#
# Usage:
#   chmod +x deploy.sh
#   ./deploy.sh                  # Check/install and run in foreground
#   ./deploy.sh --bg             # Check/install and run in background (nohup)
#   ./deploy.sh --check          # Check environment and dependencies only
#   ./deploy.sh --stop           # Stop the background process
#   ./deploy.sh --status         # Show process status and run health check
#   ./deploy.sh --systemd        # Generate a systemd service unit file
#   ./deploy.sh --skip-browser   # Skip automatic Playwright Chromium install

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

VENV_DIR="$PROJECT_DIR/.venv"
REQ_FILE="$PROJECT_DIR/requirements.txt"
ENV_FILE="$PROJECT_DIR/.env"
ENV_EXAMPLE="$PROJECT_DIR/.env.example"
RUN_DIR="$PROJECT_DIR/.run"
PID_FILE="$RUN_DIR/app.pid"
LOG_FILE="$RUN_DIR/app.log"
MIN_PY_MAJOR=3
MIN_PY_MINOR=10

MODE="fg"
SKIP_BROWSER=0

for arg in "$@"; do
  case "$arg" in
    --bg) MODE="bg" ;;
    --check) MODE="check" ;;
    --stop) MODE="stop" ;;
    --status) MODE="status" ;;
    --systemd) MODE="systemd" ;;
    --skip-browser) SKIP_BROWSER=1 ;;
    -h|--help)
      sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "[ERROR] Invalid argument: $arg (use --help for usage)" >&2
      exit 1
      ;;
  esac
done

log()  { printf "\033[1;34m[INFO]\033[0m %s\n" "$*"; }
ok()   { printf "\033[1;32m[OK]\033[0m   %s\n" "$*"; }
warn() { printf "\033[1;33m[WARN]\033[0m %s\n" "$*"; }
err()  { printf "\033[1;31m[ERR]\033[0m  %s\n" "$*" >&2; }

load_env() {
  if [[ -f "$ENV_FILE" ]]; then
    while IFS= read -r line || [[ -n "$line" ]]; do
      line="${line%$'\r'}"
      [[ -z "$line" || "$line" =~ ^[[:space:]]*# || "$line" != *"="* ]] && continue
      local key="${line%%=*}"
      local val="${line#*=}"
      key="$(echo "$key" | xargs)"
      val="$(echo "$val" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//")"
      if [[ -n "$key" && -z "${!key+x}" ]]; then
        export "$key=$val"
      fi
    done < "$ENV_FILE"
  fi
  export HOST="${HOST:-0.0.0.0}"
  export PORT="${PORT:-3636}"
  export DATA_DIR="${DATA_DIR:-./data}"
}

ensure_env_file() {
  if [[ ! -f "$ENV_FILE" ]]; then
    if [[ -f "$ENV_EXAMPLE" ]]; then
      cp "$ENV_EXAMPLE" "$ENV_FILE"
      ok "Created .env from .env.example (edit HOST/PORT in .env if needed)."
    else
      cat > "$ENV_FILE" <<EOF
HOST=0.0.0.0
PORT=3636
DATA_DIR=./data
CHROME_PATH=
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-sonnet-4-20250514
EOF
      ok "Created default .env (HOST=0.0.0.0, PORT=3636)."
    fi
  else
    ok "Found existing .env file."
  fi
  load_env
}

stop_bg() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE")"
    if kill -0 "$pid" 2>/dev/null; then
      log "Stopping process PID $pid..."
      kill "$pid" || true
      sleep 1
      if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" || true
      fi
      ok "Server stopped."
    else
      warn "PID $pid is no longer running."
    fi
    rm -f "$PID_FILE"
  else
    warn "No PID file found ($PID_FILE)."
  fi
}

detect_lan_ips() {
  local ips=""
  if command -v hostname >/dev/null 2>&1; then
    ips="$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' | grep -v '^127\.' || true)"
  fi
  if [[ -z "$ips" ]] && command -v ip >/dev/null 2>&1; then
    ips="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src") print $(i+1)}' || true)"
  fi
  echo "$ips"
}

print_access_urls() {
  log "Bind address: ${HOST}:${PORT}"
  if [[ "$HOST" == "0.0.0.0" || "$HOST" == "::" ]]; then
    ok "Local URL:   http://127.0.0.1:${PORT}"
    local ips
    ips="$(detect_lan_ips)"
    if [[ -n "$ips" ]]; then
      while IFS= read -r ip; do
        [[ -n "$ip" ]] && ok "Network URL: http://${ip}:${PORT}"
      done <<< "$ips"
    else
      warn "Could not detect LAN IP — check with: hostname -I"
    fi
  else
    ok "Access URL:  http://${HOST}:${PORT}"
  fi
}

status_bg() {
  ensure_env_file
  local running=0
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE")"
    if kill -0 "$pid" 2>/dev/null; then
      ok "Server is running in background (PID: $pid)"
      print_access_urls
      running=1
    else
      warn "PID file exists, but process $pid has stopped."
    fi
  else
    warn "No background PID file found."
  fi
  local check_host="$HOST"
  [[ "$check_host" == "0.0.0.0" ]] && check_host="127.0.0.1"
  if command -v curl >/dev/null 2>&1; then
    if curl -fsS "http://${check_host}:${PORT}/health" >/dev/null 2>&1; then
      ok "Health check OK: http://${check_host}:${PORT}/health"
      return 0
    fi
  fi
  [[ "$running" -eq 1 ]] && return 0 || return 1
}

check_python() {
  local py_cmd=""
  for candidate in python3 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$candidate" >/dev/null 2>&1; then
      py_cmd="$candidate"
      break
    fi
  done

  if [[ -z "$py_cmd" ]]; then
    err "Python 3 not found. Install it with:"
    echo "    sudo apt update && sudo apt install -y python3 python3-venv python3-pip"
    exit 1
  fi

  local ver major minor
  ver="$("$py_cmd" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')"
  major="$("$py_cmd" -c 'import sys; print(sys.version_info.major)')"
  minor="$("$py_cmd" -c 'import sys; print(sys.version_info.minor)')"

  if (( major < MIN_PY_MAJOR || (major == MIN_PY_MAJOR && minor < MIN_PY_MINOR) )); then
    err "Detected Python $ver (requires >= ${MIN_PY_MAJOR}.${MIN_PY_MINOR})."
    echo "    Please upgrade Python on this Ubuntu server before deploying."
    exit 1
  fi
  ok "Python version: $ver ($py_cmd)"

  if ! "$py_cmd" -m venv --help >/dev/null 2>&1; then
    err "python3-venv module is missing. Install it with:"
    echo "    sudo apt update && sudo apt install -y python3-venv python3-pip"
    exit 1
  fi
  PY_BIN="$py_cmd"
}

ensure_venv() {
  if [[ ! -d "$VENV_DIR" || ! -x "$VENV_DIR/bin/python" ]]; then
    log "Creating virtual environment at $VENV_DIR..."
    "$PY_BIN" -m venv "$VENV_DIR"
    ok "Virtual environment .venv created."
  else
    ok "Found existing virtual environment at $VENV_DIR"
  fi
  VENV_PY="$VENV_DIR/bin/python"
  VENV_PIP="$VENV_DIR/bin/pip"

  if ! "$VENV_PY" -m pip --version >/dev/null 2>&1; then
    log "Bootstrapping pip inside .venv..."
    "$VENV_PY" -m ensurepip --upgrade
  fi
}

check_and_install_deps() {
  if [[ ! -f "$REQ_FILE" ]]; then
    err "Missing $REQ_FILE"
    exit 1
  fi

  log "Checking packages listed in requirements.txt..."
  local missing
  missing="$("$VENV_PY" - "$REQ_FILE" <<'PY'
import importlib.metadata as md
import re, sys
from pathlib import Path

req_path = Path(sys.argv[1])
installed = {
    (d.metadata.get("Name") or "").lower().replace("_", "-")
    for d in md.distributions()
}
missing = []
for raw in req_path.read_text(encoding="utf-8").splitlines():
    line = raw.split("#", 1)[0].strip()
    if not line:
        continue
    name = re.split(r"[<>=!~;\[\s]", line, maxsplit=1)[0].strip()
    norm = name.lower().replace("_", "-")
    if norm and norm not in installed:
        missing.append(line)
print("\n".join(missing))
PY
)"

  if [[ -z "$missing" ]]; then
    ok "All packages in requirements.txt are already installed in .venv."
  else
    warn "Missing packages detected:"
    echo "$missing" | sed 's/^/    - /'
    log "Upgrading pip and installing missing packages from requirements.txt..."
    "$VENV_PIP" install --upgrade pip wheel
    "$VENV_PIP" install -r "$REQ_FILE"
    ok "All required packages installed successfully!"
  fi
}

check_browser() {
  if [[ -n "${CHROME_PATH:-}" && -x "${CHROME_PATH}" ]]; then
    ok "PDF renderer (CHROME_PATH): $CHROME_PATH"
    return 0
  fi
  for bin in chromium chromium-browser google-chrome chrome; do
    if command -v "$bin" >/dev/null 2>&1; then
      ok "System PDF renderer: $(command -v "$bin")"
      return 0
    fi
  done

  if "$VENV_PY" -c "
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    exe = Path(p.chromium.executable_path)
    raise SystemExit(0 if exe.exists() else 1)
" >/dev/null 2>&1; then
    ok "PDF renderer: Playwright Chromium is ready."
    return 0
  fi

  if [[ "$SKIP_BROWSER" -eq 1 ]]; then
    warn "No Chrome/Chromium found (skipped via --skip-browser). PDF export may fail until a browser is installed."
    return 0
  fi

  log "No Chrome/Chromium found — installing Playwright Chromium..."
  if "$VENV_PY" -m playwright install chromium; then
    ok "Playwright Chromium installed."
    warn "If PDF export reports missing system libraries (.so), run: sudo $VENV_PY -m playwright install-deps chromium"
  else
    warn "Could not auto-install Playwright Chromium. You can install Chromium manually:"
    echo "    sudo apt update && sudo apt install -y chromium-browser"
  fi
}

ensure_data_dirs() {
  "$VENV_PY" -c "
import sys
sys.path.insert(0, '$PROJECT_DIR')
from app import config
config.ensure_dirs()
print('DATA_DIR:', config.DATA_DIR)
"
  ok "Data directories are ready."
}

generate_systemd() {
  local svc_name="itm-report-studio"
  local svc_user="${SUDO_USER:-$(whoami)}"
  local svc_file="/etc/systemd/system/${svc_name}.service"
  local tmp_svc="$PROJECT_DIR/${svc_name}.service"

  cat > "$tmp_svc" <<EOF
[Unit]
Description=ITM Unified Report Studio (Weekly / Monthly / Quarterly)
After=network.target

[Service]
Type=simple
User=${svc_user}
WorkingDirectory=${PROJECT_DIR}
EnvironmentFile=${ENV_FILE}
ExecStart=${VENV_PY} ${PROJECT_DIR}/run.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

  ok "Generated systemd unit file: $tmp_svc"
  echo
  echo "To enable and start on boot, run:"
  echo "  sudo cp '$tmp_svc' '$svc_file'"
  echo "  sudo systemctl daemon-reload"
  echo "  sudo systemctl enable --now ${svc_name}"
  echo "  sudo systemctl status ${svc_name}"
}

if [[ "$MODE" == "stop" ]]; then
  stop_bg
  exit 0
fi

if [[ "$MODE" == "status" ]]; then
  status_bg
  exit $?
fi

echo "========================================================"
echo "  ITM Unified Report Studio — Ubuntu Deploy Script"
echo "========================================================"

check_python
ensure_env_file
ensure_venv
check_and_install_deps
check_browser
ensure_data_dirs

if [[ "$MODE" == "check" ]]; then
  ok "Environment check complete! Config: HOST=$HOST, PORT=$PORT, DATA_DIR=$DATA_DIR"
  exit 0
fi

if [[ "$MODE" == "systemd" ]]; then
  generate_systemd
  exit 0
fi

if [[ "$MODE" == "bg" ]]; then
  mkdir -p "$RUN_DIR"
  if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    log "Existing server is running — stopping before restart..."
    stop_bg
  fi
  log "Starting server in background (bind ${HOST}:${PORT}) ..."
  nohup "$VENV_PY" "$PROJECT_DIR/run.py" > "$LOG_FILE" 2>&1 &
  NEW_PID=$!
  echo "$NEW_PID" > "$PID_FILE"
  sleep 2
  if kill -0 "$NEW_PID" 2>/dev/null; then
    ok "Server running in background (PID: $NEW_PID)"
    print_access_urls
    log "Tail logs: tail -f '$LOG_FILE'"
    log "Stop server: ./deploy.sh --stop"
  else
    err "Server failed to start. Check log at $LOG_FILE:"
    cat "$LOG_FILE" >&2 || true
    exit 1
  fi
  exit 0
fi

log "Starting server in foreground (bind ${HOST}:${PORT}) ..."
print_access_urls
exec "$VENV_PY" "$PROJECT_DIR/run.py"
