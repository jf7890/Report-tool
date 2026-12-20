#!/usr/bin/env bash
# Deploy script cho Ubuntu Server — ITM Unified Report Studio
# Chức năng:
#   1. Kiểm tra Python 3 (>= 3.10) và module venv
#   2. Tạo / kiểm tra môi trường ảo .venv
#   3. Kiểm tra các thư viện trong requirements.txt và tự cài thư viện còn thiếu
#   4. Kiểm tra trình duyệt xuất PDF (Chrome/Chromium hoặc Playwright Chromium)
#   5. Tạo file .env (nếu chưa có) và chạy web tại HOST:PORT (mặc định 0.0.0.0:3636)
#
# Cách dùng:
#   chmod +x deploy.sh
#   ./deploy.sh                  # Kiểm tra/cài đặt & chạy foreground
#   ./deploy.sh --bg             # Kiểm tra/cài đặt & chạy nền (nohup)
#   ./deploy.sh --check          # Chỉ kiểm tra môi trường & thư viện
#   ./deploy.sh --stop           # Dừng tiến trình chạy nền
#   ./deploy.sh --status         # Kiểm tra trạng thái & health check
#   ./deploy.sh --systemd        # Tạo file cấu hình systemd service
#   ./deploy.sh --skip-browser   # Bỏ qua bước tự cài Playwright Chromium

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
      echo "[ERROR] Tham số không hợp lệ: $arg (dùng --help để xem hướng dẫn)" >&2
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
      ok "Đã tạo file .env từ .env.example (bạn có thể sửa PORT/HOST trong .env)."
    else
      cat > "$ENV_FILE" <<EOF
HOST=0.0.0.0
PORT=3636
DATA_DIR=./data
CHROME_PATH=
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-sonnet-4-20250514
EOF
      ok "Đã tạo file .env mặc định (HOST=0.0.0.0, PORT=3636)."
    fi
  else
    ok "Đã tìm thấy file .env."
  fi
  load_env
}

stop_bg() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE")"
    if kill -0 "$pid" 2>/dev/null; then
      log "Đang dừng tiến trình PID $pid..."
      kill "$pid" || true
      sleep 1
      if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" || true
      fi
      ok "Đã dừng server."
    else
      warn "PID $pid không còn chạy."
    fi
    rm -f "$PID_FILE"
  else
    warn "Không tìm thấy PID file ($PID_FILE)."
  fi
}

status_bg() {
  ensure_env_file
  local running=0
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE")"
    if kill -0 "$pid" 2>/dev/null; then
      ok "Server đang chạy nền (PID: $pid) tại http://$HOST:$PORT"
      running=1
    else
      warn "PID file tồn tại nhưng tiến trình $pid đã dừng."
    fi
  else
    warn "Không có PID file chạy nền."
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
    err "Không tìm thấy Python 3. Hãy cài bằng lệnh:"
    echo "    sudo apt update && sudo apt install -y python3 python3-venv python3-pip"
    exit 1
  fi

  local ver major minor
  ver="$("$py_cmd" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')"
  major="$("$py_cmd" -c 'import sys; print(sys.version_info.major)')"
  minor="$("$py_cmd" -c 'import sys; print(sys.version_info.minor)')"

  if (( major < MIN_PY_MAJOR || (major == MIN_PY_MAJOR && minor < MIN_PY_MINOR) )); then
    err "Python hiện tại là $ver (cần >= ${MIN_PY_MAJOR}.${MIN_PY_MINOR})."
    echo "    Hãy nâng cấp Python trên Ubuntu trước khi deploy."
    exit 1
  fi
  ok "Python version: $ver ($py_cmd)"

  if ! "$py_cmd" -m venv --help >/dev/null 2>&1; then
    err "Thiếu module python3-venv. Hãy cài bằng lệnh:"
    echo "    sudo apt update && sudo apt install -y python3-venv python3-pip"
    exit 1
  fi
  PY_BIN="$py_cmd"
}

ensure_venv() {
  if [[ ! -d "$VENV_DIR" || ! -x "$VENV_DIR/bin/python" ]]; then
    log "Chưa có .venv — đang tạo tại $VENV_DIR..."
    "$PY_BIN" -m venv "$VENV_DIR"
    ok "Đã tạo môi trường ảo .venv."
  else
    ok "Đã tìm thấy .venv tại $VENV_DIR"
  fi
  VENV_PY="$VENV_DIR/bin/python"
  VENV_PIP="$VENV_DIR/bin/pip"

  # Ensure pip works inside venv
  if ! "$VENV_PY" -m pip --version >/dev/null 2>&1; then
    log "Đang bootstrap pip trong .venv..."
    "$VENV_PY" -m ensurepip --upgrade
  fi
}

check_and_install_deps() {
  if [[ ! -f "$REQ_FILE" ]]; then
    err "Không tìm thấy $REQ_FILE"
    exit 1
  fi

  log "Đang kiểm tra các thư viện trong requirements.txt..."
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
    ok "Tất cả thư viện trong requirements.txt đều đã được cài trong .venv."
  else
    warn "Phát hiện thư viện còn thiếu:"
    echo "$missing" | sed 's/^/    - /'
    log "Đang nâng cấp pip và cài thư viện thiếu từ requirements.txt..."
    "$VENV_PIP" install --upgrade pip wheel
    "$VENV_PIP" install -r "$REQ_FILE"
    ok "Đã cài đặt đầy đủ thư viện!"
  fi
}

check_browser() {
  if [[ -n "${CHROME_PATH:-}" && -x "${CHROME_PATH}" ]]; then
    ok "Trình xuất PDF (CHROME_PATH): $CHROME_PATH"
    return 0
  fi
  for bin in chromium chromium-browser google-chrome chrome; do
    if command -v "$bin" >/dev/null 2>&1; then
      ok "Trình xuất PDF hệ thống: $(command -v "$bin")"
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
    ok "Trình xuất PDF: Playwright Chromium đã sẵn sàng."
    return 0
  fi

  if [[ "$SKIP_BROWSER" -eq 1 ]]; then
    warn "Chưa có Chrome/Chromium (đã bỏ qua do --skip-browser). Xuất PDF có thể lỗi nếu chưa cài trình duyệt."
    return 0
  fi

  log "Chưa tìm thấy Chrome/Chromium — đang cài Playwright Chromium..."
  if "$VENV_PY" -m playwright install chromium; then
    ok "Đã cài Playwright Chromium."
    warn "Nếu xuất PDF báo thiếu lib hệ thống (.so), chạy: sudo $VENV_PY -m playwright install-deps chromium"
  else
    warn "Không thể tự cài Playwright Chromium. Bạn có thể cài Chrome/Chromium trên Ubuntu hoặc chạy:"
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
  ok "Thư mục dữ liệu đã sẵn sàng."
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

  ok "Đã tạo file mẫu systemd: $tmp_svc"
  echo
  echo "Để kích hoạt chạy cùng Ubuntu, chạy các lệnh sau:"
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
  ok "Hoàn tất kiểm tra môi trường! Cấu hình hiện tại: HOST=$HOST, PORT=$PORT, DATA_DIR=$DATA_DIR"
  exit 0
fi

if [[ "$MODE" == "systemd" ]]; then
  generate_systemd
  exit 0
fi

if [[ "$MODE" == "bg" ]]; then
  mkdir -p "$RUN_DIR"
  if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    log "Server cũ đang chạy, dừng trước khi khởi động lại..."
    stop_bg
  fi
  log "Đang khởi động server nền tại http://${HOST}:${PORT} ..."
  nohup "$VENV_PY" "$PROJECT_DIR/run.py" > "$LOG_FILE" 2>&1 &
  NEW_PID=$!
  echo "$NEW_PID" > "$PID_FILE"
  sleep 2
  if kill -0 "$NEW_PID" 2>/dev/null; then
    ok "Server đang chạy nền (PID: $NEW_PID) tại http://${HOST}:${PORT}"
    log "Xem log: tail -f '$LOG_FILE'"
    log "Dừng server: ./deploy.sh --stop"
  else
    err "Server khởi động thất bại. Xem log tại $LOG_FILE:"
    cat "$LOG_FILE" >&2 || true
    exit 1
  fi
  exit 0
fi

log "Đang khởi động server (foreground) tại http://${HOST}:${PORT} ..."
exec "$VENV_PY" "$PROJECT_DIR/run.py"
