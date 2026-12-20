"""Quarterly report routes: manual entry, Excel import (multi-sheet or weekly files), live preview, PDF & email export."""
import json
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import config
from ..renderers import quarterly_renderer
from ..services import excel_service, metrics_service, pdf_service, storage_service
from .dashboard import clear_ticket_cache, read_ticket_cached

APP_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
router = APIRouter(prefix="/quarterly")


def _default_quarterly_state(cfg: dict) -> dict:
    today = date.today()
    q = (today.month - 1) // 3 + 1
    year = today.year
    q_start, q_end = excel_service.quarter_bounds(year, q)
    months = [
        {"month": f"{year}-{m:02d}", "support": 0, "onsite": 0, "update": 0, "project": 0, "total": 0}
        for m in range((q - 1) * 3 + 1, q * 3 + 1)
    ]
    weeks = []
    monday = q_start
    while monday <= q_end:
        last = min(q_end, monday.fromordinal(monday.toordinal() + 6))
        weeks.append({
            "week": f"W{monday.isocalendar().week}",
            "dates": f"{monday:%d %b} – {last:%d %b}",
            "count": 0,
        })
        monday = monday.fromordinal(monday.toordinal() + 7)

    period_label = excel_service.quarter_period_label(year, q)
    return {
        "stem": "",
        "revision": 1,
        "year": year,
        "quarter": q,
        "source": {
            "sha256": "",
            "year": year,
            "quarter": q,
            "period_label": period_label,
            "metrics": {
                "total": 0,
                "nonproject": 0,
                "project_tickets": 0,
                "closed": 0,
                "pending": 0,
                "logged_hours": 0.0,
                "support_hours": 0.0,
                "missing_hours": 0,
                "project_hours": 0.0,
                "nonproject_missing_hours": 0,
                "nonproject_closed": 0,
                "nonproject_pending": 0,
            },
            "kinds": {"Support": 0, "Onsite": 0, "Update": 0},
            "weeks": weeks,
            "months": months,
            "projects": [],
            "reconciliation": [],
            "tickets": [],
        },
        "editable": {
            "author": cfg["technician"],
            "role": cfg["role"],
            "period_label": period_label,
            "analysis_subtitle": "",
            "overview": "",
            "support_summary": "",
            "project_summary": "",
            "projects": [],
            "reflection": {
                "strengths": "",
                "improvements": "",
                "feedback": "",
                "goals": "",
                "support_needed": "",
            },
            "email": {
                "subject": f"{period_label} Performance & Development Report",
                "body": "",
            },
        },
    }


def _normalize_loaded_state(stem: str, raw: dict) -> dict:
    """Normalize existing q3-2026.json (or any saved quarterly json) for the unified form."""
    source = dict(raw.get("source") or {})
    editable = dict(raw.get("editable") or {})
    chart = metrics_service.quarterly_chart_data(source)

    # Ensure source has explicit editable kinds, weeks, months so the form can show & edit them directly
    if not source.get("kinds"):
        source["kinds"] = chart["kinds"]
    if not source.get("weeks"):
        source["weeks"] = [{"week": w["week"], "dates": w["dates"], "count": w["count"]} for w in chart["weeks"]]
    if not source.get("months") or "support" not in (source["months"][0] if source["months"] else {}):
        source["months"] = [
            {
                "month": m["month"],
                "support": m["counts"][0],
                "onsite": m["counts"][1],
                "update": m["counts"][2],
                "project": m["counts"][3],
                "total": m["counts"][4],
            }
            for m in chart["months"]
        ]

    # Attach customer & ticket_ids from source projects to editable projects so they can be viewed/edited seamlessly
    src_proj_map = {p["id"]: p for p in (source.get("projects") or [])}
    merged_projects = []
    for p in editable.get("projects") or []:
        sp = src_proj_map.get(p.get("id", ""), {})
        merged_projects.append({
            **p,
            "customer": p.get("customer") or sp.get("customer", ""),
            "ticket_ids": p.get("ticket_ids") or sp.get("ticket_ids", []),
        })
    editable["projects"] = merged_projects
    editable.setdefault("reflection", {"strengths": "", "improvements": "", "feedback": "", "goals": "", "support_needed": ""})
    editable.setdefault("email", {"subject": "", "body": ""})

    return {
        "stem": stem,
        "report_id": raw.get("report_id", stem),
        "schema_version": raw.get("schema_version", 1),
        "revision": int(raw.get("revision") or 1),
        "year": source.get("year") or 2026,
        "quarter": source.get("quarter") or 3,
        "source": source,
        "editable": editable,
        "updated_at": raw.get("updated_at", ""),
    }


def _state_from_payload(payload: dict) -> dict:
    src_in = payload.get("source") or {}
    ed_in = payload.get("editable") or {}

    metrics_in = src_in.get("metrics") or {}
    nonproject = int(float(metrics_in.get("nonproject") or 0))
    proj_tickets = int(float(metrics_in.get("project_tickets") or 0))
    total = int(float(metrics_in.get("total") or (nonproject + proj_tickets)))

    kinds_in = src_in.get("kinds") or {}
    kinds = {
        "Support": int(float(kinds_in.get("Support") or 0)),
        "Onsite": int(float(kinds_in.get("Onsite") or 0)),
        "Update": int(float(kinds_in.get("Update") or 0)),
    }

    weeks = [
        {
            "week": str(w.get("week") or f"W{i+1}").strip(),
            "dates": str(w.get("dates") or "").strip(),
            "count": int(float(w.get("count") or 0)),
        }
        for i, w in enumerate(src_in.get("weeks") or [])
    ]

    months = []
    for m in src_in.get("months") or []:
        sup = int(float(m.get("support") or 0))
        ons = int(float(m.get("onsite") or 0))
        upd = int(float(m.get("update") or 0))
        prj = int(float(m.get("project") or 0))
        tot = int(float(m.get("total") if m.get("total") not in (None, "") else (sup + ons + upd + prj)))
        months.append({
            "month": str(m.get("month") or "").strip(),
            "support": sup,
            "onsite": ons,
            "update": upd,
            "project": prj,
            "total": tot,
        })

    projects_ed = []
    projects_src = []
    for i, p in enumerate(ed_in.get("projects") or []):
        pid = str(p.get("id") or f"project-{i+1}").strip()
        raw_tids = p.get("ticket_ids") or []
        if isinstance(raw_tids, str):
            tids = [x.strip() for x in raw_tids.split(",") if x.strip()]
        else:
            tids = [str(x).strip() for x in raw_tids if str(x).strip()]
        days = float(p.get("days") or 0)
        hours = float(p.get("hours") or 0)
        ts = p.get("team_size")
        team_size = int(float(ts)) if ts not in (None, "", 0, "0") else None
        projects_ed.append({
            "id": pid,
            "title": str(p.get("title") or "Untitled project").strip(),
            "customer": str(p.get("customer") or "").strip(),
            "ticket_ids": tids,
            "start": (str(p.get("start") or "").strip() or None),
            "end": (str(p.get("end") or "").strip() or None),
            "date_basis": "actual" if p.get("date_basis") == "actual" else "planned",
            "days": days,
            "hours": hours,
            "scope": str(p.get("scope") or ""),
            "outcome": p.get("outcome") if p.get("outcome") in ("unassigned", "successful", "partial", "unsuccessful") else "unassigned",
            "role": p.get("role") if p.get("role") in ("unassigned", "lead", "co-lead", "contributor") else "unassigned",
            "team_size": team_size,
            "contribution": str(p.get("contribution") or ""),
            "result": str(p.get("result") or ""),
            "challenges": str(p.get("challenges") or ""),
            "lessons": str(p.get("lessons") or ""),
            "feedback": str(p.get("feedback") or ""),
        })
        projects_src.append({
            "id": pid,
            "title": str(p.get("title") or "Untitled project").strip(),
            "customer": str(p.get("customer") or "").strip(),
            "ticket_ids": tids,
            "planned_start": (str(p.get("start") or "").strip() or None),
            "planned_end": (str(p.get("end") or "").strip() or None),
            "days": days,
            "hours": hours,
            "scope": str(p.get("scope") or ""),
        })

    refl_in = ed_in.get("reflection") or {}
    email_in = ed_in.get("email") or {}

    return {
        "report_id": payload.get("report_id") or storage_service.quarterly_stem(ed_in.get("period_label", "")),
        "schema_version": int(payload.get("schema_version") or 1),
        "revision": int(payload.get("revision") or 1),
        "source": {
            "sha256": str(src_in.get("sha256") or ""),
            "year": int(payload.get("year") or src_in.get("year") or 2026),
            "quarter": int(payload.get("quarter") or src_in.get("quarter") or 3),
            "period_label": str(ed_in.get("period_label") or src_in.get("period_label") or ""),
            "metrics": {
                "total": total,
                "nonproject": nonproject,
                "project_tickets": proj_tickets,
                "closed": int(float(metrics_in.get("closed") or 0)),
                "pending": int(float(metrics_in.get("pending") or 0)),
                "logged_hours": round(float(metrics_in.get("logged_hours") or 0.0), 2),
                "support_hours": round(float(metrics_in.get("support_hours") or 0.0), 2),
                "missing_hours": int(float(metrics_in.get("missing_hours") or 0)),
                "project_hours": round(float(metrics_in.get("project_hours") or 0.0), 2),
                "nonproject_missing_hours": int(float(metrics_in.get("nonproject_missing_hours") or 0)),
                "nonproject_closed": int(float(metrics_in.get("nonproject_closed") or 0)),
                "nonproject_pending": int(float(metrics_in.get("nonproject_pending") or 0)),
            },
            "kinds": kinds,
            "weeks": weeks,
            "months": months,
            "projects": projects_src,
            "reconciliation": src_in.get("reconciliation") or [],
            "tickets": src_in.get("tickets") or [],
        },
        "editable": {
            "author": str(ed_in.get("author") or "").strip(),
            "role": str(ed_in.get("role") or "").strip(),
            "period_label": str(ed_in.get("period_label") or "").strip(),
            "analysis_subtitle": str(ed_in.get("analysis_subtitle") or "").strip(),
            "overview": str(ed_in.get("overview") or ""),
            "support_summary": str(ed_in.get("support_summary") or ""),
            "project_summary": str(ed_in.get("project_summary") or ""),
            "projects": projects_ed,
            "reflection": {
                "strengths": str(refl_in.get("strengths") or ""),
                "improvements": str(refl_in.get("improvements") or ""),
                "feedback": str(refl_in.get("feedback") or ""),
                "goals": str(refl_in.get("goals") or ""),
                "support_needed": str(refl_in.get("support_needed") or ""),
            },
            "email": {
                "subject": str(email_in.get("subject") or ""),
                "body": str(email_in.get("body") or ""),
            },
        },
    }


def _render_form(request: Request, state: dict):
    return templates.TemplateResponse(request, "quarterly/form.html", {
        "request": request,
        "state": state,
        "ticket_files": storage_service.list_ticket_files(),
        "nav": "quarterly",
    })


@router.get("/new", response_class=HTMLResponse)
def quarterly_new(request: Request, src: str = ""):
    cfg = config.load_config()
    state = _default_quarterly_state(cfg)
    if src:
        try:
            recs = read_ticket_cached(src)
            source = excel_service.build_quarterly_from_records(recs)
            state["year"] = source["year"]
            state["quarter"] = source["quarter"]
            state["source"] = source
            state["editable"]["period_label"] = source["period_label"]
            state["editable"]["email"]["subject"] = f"{source['period_label']} Performance & Development Report – {cfg['technician']}"
        except Exception:
            pass
    return _render_form(request, state)


@router.get("/{stem}/edit", response_class=HTMLResponse)
def quarterly_edit(request: Request, stem: str):
    safe = storage_service.safe_stem(stem)
    raw = storage_service.load_sidecar("quarterly", safe)
    if not raw:
        return RedirectResponse("/?msg=Quarterly+report+data+not+found", status_code=303)
    state = _normalize_loaded_state(safe, raw)
    return _render_form(request, state)


@router.post("/import-excel")
async def quarterly_import_excel(
    mode: str = Form("workbook"),
    sources_json: str = Form("[]"),
    files: list[UploadFile] = File(default=[]),
):
    try:
        cfg = config.load_config()
        if mode == "weekly":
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
                return JSONResponse({"error": "Please select or upload at least one weekly-ticketlist file."}, status_code=400)
            all_recs = []
            for n in names:
                all_recs.extend(read_ticket_cached(n))
            deduped = excel_service.dedupe(all_recs)
            source = excel_service.build_quarterly_from_records(deduped)
            return JSONResponse({
                "source": source,
                "count": source["metrics"]["total"],
                "period_label": source["period_label"],
                "projects_count": len(source["projects"]),
                "uploaded": uploaded_names,
            })

        # Single quarterly workbook (1 or 2 sheets: TicketExport + Project)
        valid_files = [f for f in (files or []) if f and f.filename]
        if not valid_files:
            return JSONResponse({"error": "Please select a quarterly Excel workbook."}, status_code=400)
        f = valid_files[0]
        name = Path(f.filename).name
        if not name.lower().endswith((".xlsx", ".xlsm")):
            return JSONResponse({"error": "Only Excel files (.xlsx, .xlsm) are accepted."}, status_code=400)
        content = await f.read()
        source = excel_service.load_quarterly_workbook_bytes(content, name, cfg["columns"])
        # Prepare editable project entries from imported source projects
        ed_projects = []
        for p in source.get("projects", []):
            ed_projects.append({
                "id": p["id"],
                "title": p["title"],
                "customer": p.get("customer", ""),
                "ticket_ids": p.get("ticket_ids", []),
                "start": p.get("planned_start"),
                "end": p.get("planned_end"),
                "date_basis": "planned",
                "days": p.get("days", 0),
                "hours": p.get("hours", 0),
                "scope": p.get("scope", ""),
                "outcome": "unassigned",
                "role": "unassigned",
                "team_size": None,
                "contribution": "",
                "result": "",
                "challenges": "",
                "lessons": "",
                "feedback": "",
            })
        return JSONResponse({
            "source": source,
            "editable_projects": ed_projects,
            "count": source["metrics"]["total"],
            "period_label": source["period_label"],
            "projects_count": len(ed_projects),
            "reconciled": len(source.get("reconciliation") or []),
        })
    except Exception as exc:
        return JSONResponse({"error": f"Excel read error: {exc}"}, status_code=400)


@router.post("/preview", response_class=HTMLResponse)
async def quarterly_preview(request: Request):
    payload = await request.json()
    state = _state_from_payload(payload)
    return HTMLResponse(quarterly_renderer.report_html(state))


@router.post("/email-draft")
async def quarterly_email_draft(request: Request):
    payload = await request.json()
    state = _state_from_payload(payload)
    return JSONResponse(quarterly_renderer.email_draft(state))


@router.post("/save")
async def quarterly_save(request: Request):
    payload = await request.json()
    state = _state_from_payload(payload)

    old_stem = storage_service.safe_stem(payload.get("stem", "")) if payload.get("stem") else ""
    stem = old_stem or storage_service.quarterly_stem(state["editable"]["period_label"] or "quarter")
    existing = storage_service.load_sidecar("quarterly", stem)
    if existing:
        state["revision"] = int(existing.get("revision") or 1) + 1
        state["created_at"] = existing.get("created_at")

    p = storage_service.paths("quarterly", stem)
    html_content = quarterly_renderer.report_html(state)
    p["html"].write_text(html_content, encoding="utf-8")

    # Save email text export
    email = state["editable"].get("email") or {}
    if email.get("subject") or email.get("body"):
        p["email"].write_text(
            f"Subject: {email.get('subject', '')}\n\n{email.get('body', '')}",
            encoding="utf-8",
        )

    pdf_ok = False
    pdf_error = ""
    pages = None
    try:
        _, pages = pdf_service.html_to_pdf(p["html"], p["pdf"])
        pdf_ok = True
    except Exception as exc:
        pdf_error = str(exc)

    storage_service.save_sidecar("quarterly", stem, state)
    return JSONResponse({
        "stem": stem,
        "revision": state["revision"],
        "pdf_ok": pdf_ok,
        "pdf_error": pdf_error,
        "pages": pages,
        "pdf_url": f"/download/quarterly/{stem}.pdf" if pdf_ok else "",
        "html_url": f"/download/quarterly/{stem}.html",
        "json_url": f"/download/quarterly/{stem}.json",
        "email_url": f"/download/quarterly/{stem}.txt" if p["email"].exists() else "",
        "preview_url": f"/preview-saved/quarterly/{stem}",
        "edit_url": f"/quarterly/{stem}/edit",
    })
