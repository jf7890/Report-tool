"""Monthly report routes: manual entry, multi-file Excel import, live preview, PDF export."""
from collections import Counter
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import config
from ..renderers import monthly_renderer
from ..services import excel_service, metrics_service, narrative_service, pdf_service, storage_service
from .dashboard import clear_ticket_cache, read_ticket_cached

APP_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
router = APIRouter(prefix="/monthly")


def month_options() -> list[dict]:
    seen: dict[str, int] = {}
    for f in storage_service.list_ticket_files():
        try:
            for r in read_ticket_cached(f["name"]):
                if r.get("created"):
                    key = r["created"].strftime("%Y-%m")
                    seen[key] = seen.get(key, 0) + 1
        except Exception:
            continue
    return [
        {
            "key": k,
            "label": datetime.strptime(k, "%Y-%m").strftime("%B %Y"),
            "tickets": v,
        }
        for k, v in sorted(seen.items(), reverse=True)
    ]


def build_trend(names: list[str], year: int, month: int) -> tuple[list[dict], list[dict]]:
    loaded: dict[str, list[dict]] = {}
    for n in names:
        try:
            loaded[n] = read_ticket_cached(n)
        except Exception:
            continue
    ordered = sorted(
        loaded.keys(),
        key=lambda n: (excel_service.date_range(loaded[n])[0] or datetime.max),
    )
    seen: set[str] = set()
    trend, all_recs = [], []
    for name in ordered:
        recs = loaded[name]
        fresh = [r for r in recs if str(r.get("id", "")) not in seen]
        seen.update(str(r.get("id", "")) for r in fresh if r.get("id"))
        mine = metrics_service.in_month(fresh, year, month)
        if not mine:
            continue
        all_recs.extend(mine)

        f_start, f_end = excel_service.date_range(recs)
        hours = sum(float(r["realtime"]) for r in mine if r.get("realtime"))

        whole_week = all(
            r["created"].month == month and r["created"].year == year
            for r in recs if r.get("created")
        )
        if whole_week:
            side = storage_service.load_sidecar(
                "weekly", storage_service.weekly_stem(excel_service.period_short(f_start, f_end))
            )
            if side and side.get("source") == name and side.get("hours_override"):
                hours = float(side["hours_override"])

        trend.append({
            "week": f"W{len(trend) + 1}",
            "range": excel_service.trend_label(f_start, f_end),
            "tickets": len(mine),
            "hours": round(hours, 1),
            "source": name,
        })
    return trend, all_recs


def _summary_from_recs(recs: list[dict], trend: list[dict]) -> dict:
    kinds = Counter(r["kind"] for r in recs if r.get("kind"))
    actions = Counter(r["action"] for r in recs if r.get("action"))
    onsite = [r for r in recs if (r.get("kind") or "").lower() == "onsite"]
    support = [r for r in recs if (r.get("kind") or "").lower() == "support"]
    update = [r for r in recs if (r.get("kind") or "").lower() == "update"]
    sup_rt = [float(r["realtime"]) for r in support if r.get("realtime")]
    sup_avg_min = ((sum(sup_rt) / len(sup_rt)) if sup_rt else 0.0) * 60
    onsite_hours = sum(float(r["realtime"]) for r in onsite if r.get("realtime"))
    total = sum(int(t.get("tickets", 0)) for t in trend) if trend else len(recs)
    hours = sum(float(t.get("hours", 0)) for t in trend) if trend else sum(float(r["realtime"]) for r in recs if r.get("realtime"))
    return {
        "total_tickets": total,
        "hours": round(hours, 1),
        "support_count": len(support),
        "support_avg_min": round(sup_avg_min, 1),
        "onsite_count": len(onsite),
        "onsite_hours": round(onsite_hours, 1),
        "update_count": len(update),
        "kinds": {
            "Support": int(kinds.get("Support", 0)),
            "Onsite": int(kinds.get("Onsite", 0)),
            "Update": int(kinds.get("Update", 0)),
        },
        "actions": [{"label": k, "count": int(v)} for k, v in actions.most_common()],
    }


def _default_monthly_state(cfg: dict, year: int | None = None, month: int | None = None) -> dict:
    now = datetime.now()
    y = year or now.year
    m = month or now.month
    return {
        "stem": "",
        "year": y,
        "month": m,
        "period": datetime(y, m, 1).strftime("%B %Y"),
        "technician": cfg["technician"],
        "role": cfg["role"],
        "input_mode": "manual",
        "sources": [],
        "trend": [
            {"week": "W1", "range": "", "tickets": 0, "hours": 0.0, "source": ""},
            {"week": "W2", "range": "", "tickets": 0, "hours": 0.0, "source": ""},
            {"week": "W3", "range": "", "tickets": 0, "hours": 0.0, "source": ""},
            {"week": "W4", "range": "", "tickets": 0, "hours": 0.0, "source": ""},
        ],
        "manual_summary": {
            "total_tickets": 0,
            "hours": 0.0,
            "support_count": 0,
            "support_avg_min": 0.0,
            "onsite_count": 0,
            "onsite_hours": 0.0,
            "update_count": 0,
            "kinds": {"Support": 0, "Onsite": 0, "Update": 0},
            "actions": [
                {"label": "Troubleshoot", "count": 0},
                {"label": "Config", "count": 0},
                {"label": "Install", "count": 0},
                {"label": "Check", "count": 0},
            ],
        },
        "notes_raw": "",
        "narrative": {k: "" for k, _ in narrative_service.MONTHLY_SECTIONS},
        "tickets": [],
    }


def _meta_from_payload(payload: dict) -> tuple[dict, list[dict]]:
    year_month = str(payload.get("month_key") or "")
    if "-" in year_month:
        year, mon = (int(x) for x in year_month.split("-", 1))
    else:
        year = int(payload.get("year") or datetime.now().year)
        mon = int(payload.get("month") or datetime.now().month)

    trend = []
    for row in payload.get("trend") or []:
        week = str(row.get("week") or "").strip()
        rng = str(row.get("range") or "").strip()
        tickets = int(float(row.get("tickets") or 0))
        hours = round(float(row.get("hours") or 0.0), 1)
        if not week and not rng and tickets == 0 and hours == 0:
            continue
        trend.append({
            "week": week or f"W{len(trend) + 1}",
            "range": rng,
            "tickets": tickets,
            "hours": hours,
            "source": str(row.get("source") or ""),
        })

    narr_text = payload.get("narrative") or {}
    narrative = {
        k: narrative_service.text_to_items(narr_text.get(k, ""))
        for k, _ in narrative_service.MONTHLY_SECTIONS
    }

    manual_raw = payload.get("manual_summary") or {}
    manual_summary = {
        "total_tickets": int(float(manual_raw.get("total_tickets") or 0)),
        "hours": float(manual_raw.get("hours") or 0.0),
        "support_count": int(float(manual_raw.get("support_count") or 0)),
        "support_avg_min": float(manual_raw.get("support_avg_min") or 0.0),
        "onsite_count": int(float(manual_raw.get("onsite_count") or 0)),
        "onsite_hours": float(manual_raw.get("onsite_hours") or 0.0),
        "update_count": int(float(manual_raw.get("update_count") or 0)),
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
    if payload.get("input_mode") == "manual":
        if sum(manual_summary["kinds"].values()) == 0:
            manual_summary["kinds"] = {
                "Support": manual_summary["support_count"],
                "Onsite": manual_summary["onsite_count"],
                "Update": manual_summary["update_count"],
            }

    recs = [excel_service.deserialize_ticket(t) for t in (payload.get("tickets") or [])]
    sources = list(payload.get("sources") or [])
    if not recs and sources and payload.get("input_mode") != "manual":
        _, recs = build_trend(sources, year, mon)

    meta = {
        "year": year,
        "month": mon,
        "period": str(payload.get("period") or datetime(year, mon, 1).strftime("%B %Y")).strip(),
        "technician": str(payload.get("technician") or "").strip(),
        "role": str(payload.get("role") or "").strip(),
        "input_mode": "manual" if payload.get("input_mode") == "manual" else "tickets",
        "sources": sources,
        "trend": trend,
        "manual_summary": manual_summary,
        "narrative": narrative,
        "notes_raw": str(payload.get("notes_raw") or ""),
    }
    return meta, recs


def _render_form(request: Request, state: dict):
    return templates.TemplateResponse(request, "monthly/form.html", {
        "request": request,
        "state": state,
        "sections": narrative_service.MONTHLY_SECTIONS,
        "ticket_files": storage_service.list_ticket_files(),
        "months": month_options(),
        "ai": config.ai_enabled(),
        "nav": "monthly",
    })


@router.get("/new", response_class=HTMLResponse)
def monthly_new(request: Request, month: str = ""):
    cfg = config.load_config()
    if month and "-" in month:
        year, mon = (int(x) for x in month.split("-", 1))
        state = _default_monthly_state(cfg, year, mon)
        sources = []
        for f in storage_service.list_ticket_files():
            try:
                if metrics_service.in_month(read_ticket_cached(f["name"]), year, mon):
                    sources.append(f["name"])
            except Exception:
                continue
        if sources:
            trend, recs = build_trend(sources, year, mon)
            state.update({
                "input_mode": "tickets",
                "sources": sources,
                "trend": trend,
                "manual_summary": _summary_from_recs(recs, trend),
                "tickets": [excel_service.serialize_ticket(r) for r in recs],
            })
    else:
        state = _default_monthly_state(cfg)
    return _render_form(request, state)


@router.get("/{stem}/edit", response_class=HTMLResponse)
def monthly_edit(request: Request, stem: str):
    meta = storage_service.load_sidecar("monthly", storage_service.safe_stem(stem))
    if not meta:
        return RedirectResponse("/?msg=Không+tìm+thấy+dữ+liệu+report", status_code=303)
    cfg = config.load_config()
    year = int(meta.get("year") or datetime.now().year)
    mon = int(meta.get("month") or datetime.now().month)
    state = _default_monthly_state(cfg, year, mon)

    sources = list(meta.get("sources") or [])
    trend_calc, recs = build_trend(sources, year, mon) if sources else ([], [])
    trend = meta.get("trend") or trend_calc or state["trend"]
    manual_summary = meta.get("manual_summary") or (_summary_from_recs(recs, trend) if recs else state["manual_summary"])

    state.update({
        "stem": stem,
        "period": meta.get("period", state["period"]),
        "technician": meta.get("technician", cfg["technician"]),
        "role": meta.get("role", cfg["role"]),
        "input_mode": meta.get("input_mode", "tickets" if recs else "manual"),
        "sources": sources,
        "trend": trend,
        "manual_summary": manual_summary,
        "notes_raw": meta.get("notes_raw", ""),
        "narrative": narrative_service.narrative_to_form(meta.get("narrative"), narrative_service.MONTHLY_SECTIONS),
        "tickets": [excel_service.serialize_ticket(r) for r in recs],
    })
    return _render_form(request, state)


@router.post("/import-excel")
async def monthly_import_excel(
    month_key: str = Form(""),
    sources_json: str = Form("[]"),
    files: list[UploadFile] = File(default=[]),
):
    import json
    try:
        cfg = config.load_config()
        uploaded_names = []
        for f in files or []:
            if not f or not f.filename:
                continue
            name = Path(f.filename).name
            if not name.lower().endswith((".xlsx", ".xlsm")):
                continue
            content = await f.read()
            config.ensure_dirs()
            (config.TICKET_DIR / name).write_bytes(content)
            uploaded_names.append(name)
        if uploaded_names:
            clear_ticket_cache()

        selected_names = json.loads(sources_json or "[]")
        names = list(dict.fromkeys(list(selected_names) + uploaded_names))
        if not names:
            return JSONResponse({"error": "Vui lòng chọn hoặc upload ít nhất 1 file Excel."}, status_code=400)

        # Auto-detect month if not provided
        if not month_key or "-" not in month_key:
            all_dates = []
            for n in names:
                for r in read_ticket_cached(n):
                    if r.get("created"):
                        all_dates.append(r["created"])
            if not all_dates:
                return JSONResponse({"error": "Không tìm thấy ngày Created trong các file đã chọn."}, status_code=400)
            from collections import Counter
            ym = Counter(d.strftime("%Y-%m") for d in all_dates).most_common(1)[0][0]
            month_key = ym

        year, mon = (int(x) for x in month_key.split("-", 1))
        trend, recs = build_trend(names, year, mon)
        summary = _summary_from_recs(recs, trend)
        return JSONResponse({
            "month_key": month_key,
            "period": datetime(year, mon, 1).strftime("%B %Y"),
            "sources": names,
            "uploaded": uploaded_names,
            "trend": trend,
            "manual_summary": summary,
            "tickets": [excel_service.serialize_ticket(r) for r in recs],
            "count": len(recs),
        })
    except Exception as exc:
        return JSONResponse({"error": f"Lỗi import Excel: {exc}"}, status_code=400)


@router.post("/preview", response_class=HTMLResponse)
async def monthly_preview(request: Request):
    payload = await request.json()
    meta, recs = _meta_from_payload(payload)
    return HTMLResponse(monthly_renderer.build_html(recs, meta))


@router.post("/save")
async def monthly_save(request: Request):
    payload = await request.json()
    meta, recs = _meta_from_payload(payload)

    old_stem = storage_service.safe_stem(payload.get("stem", "")) if payload.get("stem") else ""
    stem = storage_service.monthly_stem(meta["period"])
    if old_stem and old_stem != stem:
        storage_service.delete_report("monthly", old_stem)

    existing = storage_service.load_sidecar("monthly", stem)
    if existing:
        meta["created_at"] = existing.get("created_at")

    p = storage_service.paths("monthly", stem)
    html_content = monthly_renderer.build_html(recs, meta)
    p["html"].write_text(html_content, encoding="utf-8")

    pdf_ok = False
    pdf_error = ""
    pages = None
    try:
        _, pages = pdf_service.html_to_pdf(p["html"], p["pdf"])
        pdf_ok = True
    except Exception as exc:
        pdf_error = str(exc)

    storage_service.save_sidecar("monthly", stem, meta)
    return JSONResponse({
        "stem": stem,
        "pdf_ok": pdf_ok,
        "pdf_error": pdf_error,
        "pages": pages,
        "pdf_url": f"/download/monthly/{stem}.pdf" if pdf_ok else "",
        "html_url": f"/download/monthly/{stem}.html",
        "preview_url": f"/preview-saved/monthly/{stem}",
        "edit_url": f"/monthly/{stem}/edit",
    })
