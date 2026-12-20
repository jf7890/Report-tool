"""Dashboard, file uploads, downloads, deletions, and settings."""
import shutil
from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import config
from ..services import excel_service, pdf_service, storage_service

APP_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
router = APIRouter()

_ticket_cache: dict[tuple[str, float], list[dict]] = {}


def read_ticket_cached(name: str) -> list[dict]:
    path = storage_service.ticket_path(name)
    key = (str(path), path.stat().st_mtime)
    if key not in _ticket_cache:
        for stale in [k for k in _ticket_cache if k[0] == key[0]]:
            del _ticket_cache[stale]
        _ticket_cache[key] = excel_service.load_tickets(path, config.load_config()["columns"])
    return _ticket_cache[key]


def clear_ticket_cache() -> None:
    _ticket_cache.clear()


@router.get("/", response_class=HTMLResponse)
def dashboard_home(request: Request):
    tickets = storage_service.list_ticket_files()
    weekly_list = storage_service.list_reports("weekly")
    monthly_list = storage_service.list_reports("monthly")
    quarterly_list = storage_service.list_reports("quarterly")
    return templates.TemplateResponse(request, "dashboard.html", {
        "request": request,
        "tickets": tickets,
        "weekly": weekly_list,
        "monthly": monthly_list,
        "quarterly": quarterly_list,
        "msg": request.query_params.get("msg", ""),
        "ai": config.ai_enabled(),
        "browser": pdf_service.find_browser(),
        "nav": "dashboard",
    })


@router.post("/upload")
async def upload_ticket(file: UploadFile = File(...), go: str = Form("weekly")):
    config.ensure_dirs()
    name = Path(file.filename or "").name
    if not name.lower().endswith((".xlsx", ".xlsm")):
        return RedirectResponse("/?msg=Chỉ+chấp+nhận+file+.xlsx", status_code=303)
    target = config.TICKET_DIR / name
    with target.open("wb") as fh:
        shutil.copyfileobj(file.file, fh)
    clear_ticket_cache()
    if go == "stay":
        return RedirectResponse(f"/?msg=Đã+upload+{name}", status_code=303)
    if go == "quarterly":
        return RedirectResponse(f"/quarterly/new?src={name}", status_code=303)
    return RedirectResponse(f"/weekly/new?src={name}", status_code=303)


@router.post("/ticket/delete")
def ticket_delete(name: str = Form(...)):
    path = storage_service.ticket_path(name)
    if path.exists():
        path.unlink()
    clear_ticket_cache()
    return RedirectResponse("/?msg=Đã+xóa+file+ticket", status_code=303)


@router.post("/report/delete")
def report_delete(kind: str = Form(...), stem: str = Form(...)):
    if kind in ("weekly", "monthly", "quarterly"):
        storage_service.delete_report(kind, storage_service.safe_stem(stem))
    return RedirectResponse("/?msg=Đã+xóa+report", status_code=303)


@router.get("/preview-saved/{kind}/{stem}", response_class=HTMLResponse)
def preview_saved(kind: str, stem: str):
    if kind not in ("weekly", "monthly", "quarterly"):
        return HTMLResponse("<p>Invalid report type.</p>", status_code=400)
    p = storage_service.paths(kind, storage_service.safe_stem(stem))["html"]
    if not p.exists() and kind == "quarterly":
        # Render dynamically from saved JSON if HTML export wasn't saved yet
        from ..renderers import quarterly_renderer
        meta = storage_service.load_sidecar("quarterly", storage_service.safe_stem(stem))
        if meta:
            return HTMLResponse(quarterly_renderer.report_html(meta))
    if not p.exists():
        return HTMLResponse("<p>Không tìm thấy file xem trước.</p>", status_code=404)
    return HTMLResponse(p.read_text(encoding="utf-8"))


@router.get("/download/ticket/{name}")
def download_ticket(name: str):
    p = storage_service.ticket_path(name)
    if not p.exists():
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(p, filename=p.name)


@router.get("/download/{kind}/{stem}.{ext}")
def download_report(kind: str, stem: str, ext: str):
    if kind not in ("weekly", "monthly", "quarterly") or ext not in ("pdf", "html", "json", "txt"):
        return JSONResponse({"error": "bad request"}, status_code=400)
    safe = storage_service.safe_stem(stem)
    p_map = storage_service.paths(kind, safe)
    key = "email" if ext == "txt" else ext
    p = p_map.get(key)
    if (not p or not p.exists()) and kind == "quarterly" and ext == "pdf" and safe == "q3-2026":
        legacy = config.QUARTERLY_EXPORTS_DIR / "quarterly_report_Q3_2026.pdf"
        if legacy.exists():
            p = legacy
    if not p or not p.exists():
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(p, filename=p.name)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    headers = {}
    for f in storage_service.list_ticket_files()[:8]:
        try:
            headers[f["name"]] = excel_service.excel_headers(storage_service.ticket_path(f["name"]))
        except Exception:
            continue
    return templates.TemplateResponse(request, "settings.html", {
        "request": request,
        "cfg": config.load_config(),
        "defaults": config.DEFAULT_COLUMNS,
        "headers": headers,
        "data_dir": str(config.DATA_DIR),
        "browser": pdf_service.find_browser(),
        "ai": config.ai_enabled(),
        "model": config.anthropic_model(),
        "msg": request.query_params.get("msg", ""),
        "nav": "settings",
    })


@router.post("/settings")
async def settings_save(request: Request):
    form = dict(await request.form())
    cfg = config.load_config()
    cfg["technician"] = str(form.get("technician", "")).strip()
    cfg["role"] = str(form.get("role", "")).strip()
    cfg["columns"] = {
        k: (str(form.get(f"col_{k}") or v)).strip()
        for k, v in config.DEFAULT_COLUMNS.items()
    }
    config.save_config(cfg)
    clear_ticket_cache()
    return RedirectResponse("/settings?msg=Đã+lưu+cài+đặt", status_code=303)
