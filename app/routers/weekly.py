"""Weekly report routes: manual entry, Excel import, live preview, PDF export."""
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import config
from ..renderers import weekly_renderer
from ..services import excel_service, metrics_service, narrative_service, pdf_service, storage_service
from .dashboard import clear_ticket_cache, read_ticket_cached

APP_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
router = APIRouter(prefix="/weekly")


def _default_weekly_state(cfg: dict) -> dict:
    return {
        "source": "",
        "stem": "",
        "input_mode": "manual",
        "technician": cfg["technician"],
        "role": cfg["role"],
        "period": "",
        "period_short": "report",
        "hours_override": None,
        "ticket_history_max": 0,
        "notes_raw": "",
        "narrative": {k: "" for k, _ in narrative_service.WEEKLY_SECTIONS},
        "manual_summary": {
            "total_tickets": 0,
            "hours": 0.0,
            "onsite_count": 0,
            "onsite_hours": 0.0,
            "support_count": 0,
            "support_avg_min": 0.0,
            "update_count": 0,
            "busiest_customer": "",
            "busiest_hours": 0.0,
            "kinds": {"Support": 0, "Onsite": 0, "Update": 0},
            "actions": [
                {"label": "Troubleshoot", "count": 0},
                {"label": "Config", "count": 0},
                {"label": "Install", "count": 0},
                {"label": "Check", "count": 0},
            ],
        },
        "tickets": [],
    }


def _meta_from_payload(payload: dict) -> tuple[dict, list[dict]]:
    recs = [excel_service.deserialize_ticket(t) for t in (payload.get("tickets") or [])]
    # Keep tickets that have at least one meaningful field
    recs = [r for r in recs if any((r["id"], r["customer"], r["subject"], r["kind"], r["action"]))]
    narr_text = payload.get("narrative") or {}
    narrative = {
        k: narrative_service.text_to_items(narr_text.get(k, ""))
        for k, _ in narrative_service.WEEKLY_SECTIONS
    }
    ov_raw = payload.get("hours_override")
    override = excel_service.parse_float(ov_raw) if ov_raw not in (None, "") else None

    manual_raw = payload.get("manual_summary") or {}
    manual_summary = {
        "total_tickets": int(float(manual_raw.get("total_tickets") or 0)),
        "hours": float(manual_raw.get("hours") or 0.0),
        "onsite_count": int(float(manual_raw.get("onsite_count") or 0)),
        "onsite_hours": float(manual_raw.get("onsite_hours") or 0.0),
        "support_count": int(float(manual_raw.get("support_count") or 0)),
        "support_avg_min": float(manual_raw.get("support_avg_min") or 0.0),
        "update_count": int(float(manual_raw.get("update_count") or 0)),
        "busiest_customer": str(manual_raw.get("busiest_customer") or "").strip(),
        "busiest_hours": float(manual_raw.get("busiest_hours") or 0.0),
        "kinds": {
            "Support": int(float((manual_raw.get("kinds") or {}).get("Support") or 0)),
            "Onsite": int(float((manual_raw.get("kinds") or {}).get("Onsite") or 0)),
            "Update": int(float((manual_raw.get("kinds") or {}).get("Update") or 0)),
        },
        "actions": [
            {"label": str(a.get("label") or "").strip(), "count": int(float(a.get("count") or 0))}
            for a in (manual_raw.get("actions") or [])
            if str(a.get("label") or "").strip()
        ],
    }
    # If mode is manual and kinds weren't explicitly filled separately, sync from support/onsite/update
    if payload.get("input_mode") == "manual":
        if sum(manual_summary["kinds"].values()) == 0:
            manual_summary["kinds"] = {
                "Support": manual_summary["support_count"],
                "Onsite": manual_summary["onsite_count"],
                "Update": manual_summary["update_count"],
            }

    meta = {
        "source": str(payload.get("source") or "").strip(),
        "input_mode": "manual" if payload.get("input_mode") == "manual" else "tickets",
        "technician": str(payload.get("technician") or "").strip(),
        "role": str(payload.get("role") or "").strip(),
        "period": str(payload.get("period") or "").strip(),
        "period_short": str(payload.get("period_short") or "report").strip() or "report",
        "hours_override": override,
        "ticket_history_max": int(float(payload.get("ticket_history_max") or 0)),
        "narrative": narrative,
        "notes_raw": str(payload.get("notes_raw") or ""),
        "manual_summary": manual_summary,
        "tickets_snapshot": [excel_service.serialize_ticket(r) for r in recs],
    }
    return meta, recs


def _summary_from_recs(recs: list[dict], hours_override: float | None = None) -> dict:
    m = metrics_service.weekly_metrics(recs, hours_override)
    return {
        "total_tickets": m["n"],
        "hours": round(m["hours"], 2),
        "raw_hours": round(m["raw_hours"], 2),
        "onsite_count": len(m["onsite"]),
        "onsite_hours": round(m["onsite_hours"], 2),
        "support_count": len(m["support"]),
        "support_avg_min": round(m["support_avg"] * 60, 1),
        "update_count": len(m["update"]),
        "busiest_customer": m["busiest"][0] if m["busiest"][0] != "—" else "",
        "busiest_hours": round(m["busiest"][1], 2),
        "kinds": {
            "Support": int(m["kinds"].get("Support", 0)),
            "Onsite": int(m["kinds"].get("Onsite", 0)),
            "Update": int(m["kinds"].get("Update", 0)),
        },
        "actions": [{"label": k, "count": int(v)} for k, v in m["actions"].most_common()],
    }


def _render_form(request: Request, state: dict):
    return templates.TemplateResponse(request, "weekly/form.html", {
        "request": request,
        "state": state,
        "sections": narrative_service.WEEKLY_SECTIONS,
        "ticket_files": storage_service.list_ticket_files(),
        "ai": config.ai_enabled(),
        "nav": "weekly",
    })


@router.get("/new", response_class=HTMLResponse)
def weekly_new(request: Request, src: str = ""):
    cfg = config.load_config()
    state = _default_weekly_state(cfg)
    if src:
        try:
            recs = read_ticket_cached(src)
            start, end = excel_service.date_range(recs)
            state.update({
                "source": src,
                "input_mode": "tickets",
                "period": excel_service.period_label(start, end),
                "period_short": excel_service.period_short(start, end),
                "manual_summary": _summary_from_recs(recs),
                "tickets": [excel_service.serialize_ticket(r) for r in sorted(recs, key=lambda x: x["created"] or datetime.min)],
            })
        except Exception:
            pass
    return _render_form(request, state)


@router.get("/{stem}/edit", response_class=HTMLResponse)
def weekly_edit(request: Request, stem: str):
    meta = storage_service.load_sidecar("weekly", storage_service.safe_stem(stem))
    if not meta:
        return RedirectResponse("/?msg=Report+data+not+found", status_code=303)
    cfg = config.load_config()
    state = _default_weekly_state(cfg)
    recs: list[dict] = []
    if meta.get("tickets_snapshot"):
        recs = [excel_service.deserialize_ticket(t) for t in meta["tickets_snapshot"]]
    elif meta.get("source"):
        try:
            recs = read_ticket_cached(meta["source"])
        except Exception:
            recs = []

    manual_summary = meta.get("manual_summary") or (_summary_from_recs(recs, meta.get("hours_override")) if recs else state["manual_summary"])
    state.update({
        "stem": stem,
        "source": meta.get("source", ""),
        "input_mode": meta.get("input_mode", "tickets" if recs else "manual"),
        "technician": meta.get("technician", cfg["technician"]),
        "role": meta.get("role", cfg["role"]),
        "period": meta.get("period", ""),
        "period_short": meta.get("period_short", "report"),
        "hours_override": meta.get("hours_override"),
        "ticket_history_max": meta.get("ticket_history_max", 0),
        "notes_raw": meta.get("notes_raw", ""),
        "narrative": narrative_service.narrative_to_form(meta.get("narrative"), narrative_service.WEEKLY_SECTIONS),
        "manual_summary": manual_summary,
        "tickets": [excel_service.serialize_ticket(r) for r in sorted(recs, key=lambda x: x["created"] or datetime.min)],
    })
    return _render_form(request, state)


@router.post("/import-excel")
async def weekly_import_excel(file: UploadFile = File(None), existing_name: str = ""):
    try:
        cfg = config.load_config()
        if file is not None and file.filename:
            name = Path(file.filename).name
            if not name.lower().endswith((".xlsx", ".xlsm")):
                return JSONResponse({"error": "Only Excel files (.xlsx, .xlsm) are accepted."}, status_code=400)
            content = await file.read()
            config.ensure_dirs()
            (config.TICKET_DIR / name).write_bytes(content)
            clear_ticket_cache()
            recs = excel_service.load_tickets_bytes(content, name, cfg["columns"])
            source_name = name
        elif existing_name:
            recs = read_ticket_cached(existing_name)
            source_name = existing_name
        else:
            return JSONResponse({"error": "Please select an Excel file."}, status_code=400)

        start, end = excel_service.date_range(recs)
        sorted_recs = sorted(recs, key=lambda x: x["created"] or datetime.min)
        summary = _summary_from_recs(sorted_recs)
        return JSONResponse({
            "source": source_name,
            "period": excel_service.period_label(start, end),
            "period_short": excel_service.period_short(start, end),
            "manual_summary": summary,
            "tickets": [excel_service.serialize_ticket(r) for r in sorted_recs],
            "count": len(sorted_recs),
        })
    except Exception as exc:
        return JSONResponse({"error": f"Excel read error: {exc}"}, status_code=400)


@router.post("/preview", response_class=HTMLResponse)
async def weekly_preview(request: Request):
    payload = await request.json()
    meta, recs = _meta_from_payload(payload)
    return HTMLResponse(weekly_renderer.build_html(recs, meta))


@router.post("/save")
async def weekly_save(request: Request):
    payload = await request.json()
    meta, recs = _meta_from_payload(payload)

    old_stem = storage_service.safe_stem(payload.get("stem", "")) if payload.get("stem") else ""
    stem = storage_service.weekly_stem(meta["period_short"])
    if old_stem and old_stem != stem:
        storage_service.delete_report("weekly", old_stem)

    existing = storage_service.load_sidecar("weekly", stem)
    if existing:
        meta["created_at"] = existing.get("created_at")

    p = storage_service.paths("weekly", stem)
    html_content = weekly_renderer.build_html(recs, meta)
    p["html"].write_text(html_content, encoding="utf-8")

    pdf_ok = False
    pdf_error = ""
    pages = None
    try:
        _, pages = pdf_service.html_to_pdf(p["html"], p["pdf"])
        pdf_ok = True
    except Exception as exc:
        pdf_error = str(exc)

    storage_service.save_sidecar("weekly", stem, meta)
    return JSONResponse({
        "stem": stem,
        "pdf_ok": pdf_ok,
        "pdf_error": pdf_error,
        "pages": pages,
        "pdf_url": f"/download/weekly/{stem}.pdf" if pdf_ok else "",
        "html_url": f"/download/weekly/{stem}.html",
        "preview_url": f"/preview-saved/weekly/{stem}",
        "edit_url": f"/weekly/{stem}/edit",
    })
