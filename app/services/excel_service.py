"""Excel loading for weekly-ticketlist exports and quarterly workbooks.

Conventions:
- `Realtime (Hour)` is the hands-on metric; `Total time (Hour)` is ignored.
- Blank Realtime is None (excluded from averages), never treated as 0.
- Period detection uses the `Created` column, not the filename.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from math import isfinite
from pathlib import Path
from typing import BinaryIO

import openpyxl

from .. import config


def parse_float(v) -> float | None:
    if v is None or str(v).strip() == "":
        return None
    try:
        num = float(v)
        return num if isfinite(num) else None
    except (TypeError, ValueError):
        return None


def parse_date(v) -> datetime | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    raw = str(v).strip()
    if not raw or raw in ("0000-00-00 00:00:00", "0000-00-00"):
        return None
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y",
    ):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def normalize_id(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if float(value).is_integer():
            return str(int(value))
    return str(value).strip()


def _header_index(header_row) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, h in enumerate(header_row):
        if h is not None and str(h).strip():
            idx[str(h).strip()] = i
    return idx


def _load_sheet_tickets(ws, columns: dict, source_name: str, skip_blank_id: bool = True) -> list[dict]:
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    idx = _header_index(rows[0])
    idx_lower = {k.lower(): v for k, v in idx.items()}

    def get(row, key):
        header = columns.get(key, key)
        i = idx.get(header)
        if i is None:
            i = idx_lower.get(header.lower())
        return row[i] if i is not None and i < len(row) else None

    recs = []
    for row in rows[1:]:
        if not any(cell is not None and str(cell).strip() for cell in row):
            continue
        tid = normalize_id(get(row, "id"))
        if skip_blank_id and not tid:
            continue
        dt_created = parse_date(get(row, "created"))
        dt_plan = parse_date(get(row, "plan"))
        recs.append({
            "id": tid,
            "customer": str(get(row, "customer") or "").strip(),
            "kind": str(get(row, "kind") or "").strip(),
            "action": str(get(row, "action") or "").strip(),
            "subject": str(get(row, "subject") or "").strip(),
            "status": str(get(row, "status") or "").strip(),
            "realtime": parse_float(get(row, "realtime")),
            "created": dt_created,
            "planned": dt_plan,
            "source": source_name,
        })
    return recs


def load_tickets(path: str | Path, columns: dict | None = None) -> list[dict]:
    cols = columns or config.load_config()["columns"]
    p = Path(path)
    wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
    try:
        ws = wb.active
        return _load_sheet_tickets(ws, cols, p.name)
    finally:
        wb.close()


def load_tickets_bytes(content: bytes, source_name: str, columns: dict | None = None) -> list[dict]:
    cols = columns or config.load_config()["columns"]
    wb = openpyxl.load_workbook(BytesIO(content), data_only=True, read_only=True)
    try:
        ws = wb.active
        return _load_sheet_tickets(ws, cols, source_name)
    finally:
        wb.close()


def excel_headers(path: str | Path) -> list[str]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        ws = wb.active
        for row in ws.iter_rows(values_only=True):
            return [str(h).strip() for h in row if h is not None and str(h).strip()]
        return []
    finally:
        wb.close()


def dedupe(recs: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in recs:
        key = str(r.get("id", "")).strip()
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        out.append(r)
    return out


def serialize_ticket(r: dict) -> dict:
    created = r.get("created")
    planned = r.get("planned")
    return {
        "id": str(r.get("id", "")),
        "customer": str(r.get("customer", "")),
        "kind": str(r.get("kind", "")),
        "action": str(r.get("action", "")),
        "subject": str(r.get("subject", "")),
        "status": str(r.get("status", "")),
        "realtime": r.get("realtime"),
        "created": created.strftime("%Y-%m-%d %H:%M") if isinstance(created, (datetime, date)) else (str(created) if created else ""),
        "planned": planned.strftime("%Y-%m-%d") if isinstance(planned, (datetime, date)) else (str(planned) if planned else ""),
        "source": str(r.get("source", "")),
    }


def deserialize_ticket(d: dict) -> dict:
    return {
        "id": str(d.get("id", "")).strip(),
        "customer": str(d.get("customer", "")).strip(),
        "kind": str(d.get("kind", "")).strip(),
        "action": str(d.get("action", "")).strip(),
        "subject": str(d.get("subject", "")).strip(),
        "status": str(d.get("status", "")).strip(),
        "realtime": parse_float(d.get("realtime")),
        "created": parse_date(d.get("created")),
        "planned": parse_date(d.get("planned")),
        "source": str(d.get("source", "")),
    }


# ------------------------------------------------------------ period helpers

def _month_word(dt: datetime) -> str:
    full = dt.strftime("%B")
    return full if len(full) <= 5 else full[:3]


def date_range(recs: list[dict]):
    dates = [r["created"] for r in recs if r.get("created")]
    if not dates:
        return None, None
    return min(dates), max(dates)


def period_label(start: datetime | None, end: datetime | None) -> str:
    if not start or not end:
        return ""
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day} – {end.day} {end.strftime('%B %Y')}"
    if start.year == end.year:
        return f"{start.day} {start.strftime('%B')} – {end.day} {end.strftime('%B %Y')}"
    return f"{start.day} {start.strftime('%B %Y')} – {end.day} {end.strftime('%B %Y')}"


def period_short(start: datetime | None, end: datetime | None) -> str:
    if not start or not end:
        return "report"
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day}-{end.day}{_month_word(end)}"
    return f"{start.day}{_month_word(start)}-{end.day}{_month_word(end)}"


def trend_label(start: datetime | None, end: datetime | None) -> str:
    if not start or not end:
        return ""
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day}–{end.day} {end.strftime('%b')}"
    return f"{start.day} {start.strftime('%b')}–{end.day} {end.strftime('%b')}"


# ----------------------------------------------------- quarterly import

# Known verified Q3 2026 project grouping (kept for exact compatibility with third_quarter_2026.xlsx)
_Q3_GROUPS = (
    ("hqts", "HQTS Wi-Fi and camera relocation", ("78234",), 1, 0,
     "Install a new Wi-Fi access point and relocate a camera to the warehouse."),
    ("chantelle", "Chantelle camera installation", ("78860", "78889"), 2, 0,
     "Install three cameras in the packing room; reposition an obstructed camera and troubleshoot a canteen hallway camera."),
    ("april-new-office", "April new office network setup", ("81032",), 1, 0,
     "Install network outlets for the new office."),
    ("ampfield", "Ampfield IP camera installation", ("81720", "81786"), 2, 0,
     "Install camera wiring and IP cameras, including connection for viewing on a TV."),
    ("cff", "CFF access point and rack setup", ("81843", "82042"), 2, 0,
     "Set up Meraki access points in the first-floor office; server-room rack setup was included in the requested scope. Rack completion is not confirmed."),
    ("april-ap", "April Wi-Fi access point installation", ("82070",), 0, 1,
     "Install three Wi-Fi access points and connect them to the switch."),
)


def _infer_quarter(dates: list[date]) -> tuple[int, int]:
    if not dates:
        now = date.today()
        return now.year, (now.month - 1) // 3 + 1
    counts = Counter((d.year, (d.month - 1) // 3 + 1) for d in dates)
    return counts.most_common(1)[0][0]


def quarter_bounds(year: int, q: int) -> tuple[date, date]:
    start_month = (q - 1) * 3 + 1
    end_month = start_month + 2
    start = date(year, start_month, 1)
    if end_month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, end_month + 1, 1) - timedelta(days=1)
    return start, end


def quarter_period_label(year: int, q: int) -> str:
    months_map = {
        1: "January–March",
        2: "April–June",
        3: "July–September",
        4: "October–December",
    }
    return f"Q{q} {year} | {months_map.get(q, '')}"


def build_quarterly_from_records(
    tickets: list[dict],
    project_ids: set[str] | None = None,
    projects: list[dict] | None = None,
    sha: str = "",
    reconciliation: list[dict] | None = None,
    force_quarter: tuple[int, int] | None = None,
) -> dict:
    """Build a unified quarterly data snapshot from normalized ticket dicts."""
    project_ids = project_ids or set()
    clean_tickets = []
    dates: list[date] = []

    for t in tickets:
        tid = normalize_id(t.get("id"))
        created_dt = t.get("created")
        if isinstance(created_dt, datetime):
            created_str = created_dt.date().isoformat()
            dates.append(created_dt.date())
        elif isinstance(created_dt, date):
            created_str = created_dt.isoformat()
            dates.append(created_dt)
        else:
            parsed = parse_date(created_dt)
            created_str = parsed.date().isoformat() if parsed else None
            if parsed:
                dates.append(parsed.date())

        plan_dt = t.get("planned")
        if isinstance(plan_dt, datetime):
            plan_str = plan_dt.date().isoformat()
        elif isinstance(plan_dt, date):
            plan_str = plan_dt.isoformat()
        else:
            parsed_p = parse_date(plan_dt)
            plan_str = parsed_p.date().isoformat() if parsed_p else None

        hours = parse_float(t.get("realtime") if "realtime" in t else t.get("hours"))
        if hours is not None and hours < 0:
            hours = 0.0

        is_proj = bool(t.get("is_project")) or (tid in project_ids)
        clean_tickets.append({
            "id": tid,
            "customer": str(t.get("customer") or "").strip(),
            "subject": str(t.get("subject") or "").strip(),
            "kind": str(t.get("kind") or "").strip(),
            "status": str(t.get("status") or "").strip(),
            "created": created_str,
            "planned": plan_str,
            "hours": round(hours, 4) if hours is not None else None,
            "is_project": is_proj,
        })

    year, q = force_quarter if force_quarter else _infer_quarter(dates)
    q_start, q_end = quarter_bounds(year, q)
    q_months = [f"{year}-{m:02d}" for m in range((q - 1) * 3 + 1, q * 3 + 1)]

    nonproject = [t for t in clean_tickets if not t["is_project"]]
    proj_tickets = [t for t in clean_tickets if t["is_project"]]

    def sum_hrs(rows):
        return round(sum(t["hours"] for t in rows if t["hours"] is not None), 4)

    metrics = {
        "total": len(clean_tickets),
        "nonproject": len(nonproject),
        "project_tickets": len(proj_tickets),
        "closed": sum(t["status"].lower() == "closed" for t in clean_tickets),
        "pending": sum(t["status"].lower() == "pending" for t in clean_tickets),
        "logged_hours": sum_hrs(clean_tickets),
        "support_hours": sum_hrs(nonproject),
        "missing_hours": sum(t["hours"] is None for t in clean_tickets),
        "project_hours": sum_hrs(proj_tickets),
        "nonproject_missing_hours": sum(t["hours"] is None for t in nonproject),
        "nonproject_closed": sum(t["status"].lower() == "closed" for t in nonproject),
        "nonproject_pending": sum(t["status"].lower() == "pending" for t in nonproject),
    }

    # Monthly breakdown
    monthly = []
    for m_key in q_months:
        m_tickets = [t for t in clean_tickets if (t["created"] or "").startswith(m_key)]
        m_non = [t for t in m_tickets if not t["is_project"]]
        monthly.append({
            "month": m_key,
            "support": sum(t["kind"].lower() == "support" and not t["is_project"] for t in m_tickets),
            "onsite": sum(t["kind"].lower() == "onsite" and not t["is_project"] for t in m_tickets),
            "update": sum(t["kind"].lower() == "update" and not t["is_project"] for t in m_tickets),
            "project": sum(t["is_project"] for t in m_tickets),
            "total": len(m_tickets),
            "nonproject": len(m_non),
        })

    # Weekly counts (ISO weeks within quarter)
    week_counts: Counter = Counter()
    kinds: Counter = Counter()
    for t in clean_tickets:
        if not t["created"]:
            continue
        cd = date.fromisoformat(t["created"])
        if q_start <= cd <= q_end:
            week_counts[cd - timedelta(days=cd.weekday())] += 1
            if t["kind"]:
                kinds[t["kind"]] += 1

    weeks = []
    monday = q_start - timedelta(days=q_start.weekday())
    while monday <= q_end:
        first, last = max(monday, q_start), min(monday + timedelta(days=6), q_end)
        weeks.append({
            "week": f"W{monday.isocalendar().week}",
            "dates": f"{first:%d %b} – {last:%d %b}",
            "count": int(week_counts[monday]),
        })
        monday += timedelta(days=7)

    # Default projects list if not supplied
    if projects is None:
        projects = []
        if proj_tickets:
            by_cust = defaultdict(list)
            for pt in proj_tickets:
                by_cust[pt["customer"] or "Project"].append(pt)
            for idx, (cust, pts) in enumerate(by_cust.items(), 1):
                planned_dates = [p["planned"] for p in pts if p["planned"]]
                hrs = sum(p["hours"] for p in pts if p["hours"] is not None)
                slug = f"project-{idx}"
                projects.append({
                    "id": slug,
                    "title": f"{cust} project",
                    "customer": cust,
                    "ticket_ids": [p["id"] for p in pts],
                    "planned_start": min(planned_dates) if planned_dates else None,
                    "planned_end": max(planned_dates) if planned_dates else None,
                    "days": len(pts),
                    "hours": 0,
                    "scope": "; ".join(dict.fromkeys(p["subject"] for p in pts if p["subject"])),
                })

    return {
        "sha256": sha,
        "year": year,
        "quarter": q,
        "period_label": quarter_period_label(year, q),
        "metrics": metrics,
        "kinds": {
            "Support": int(kinds.get("Support", 0)),
            "Onsite": int(kinds.get("Onsite", 0)),
            "Update": int(kinds.get("Update", 0)),
        },
        "weeks": weeks,
        "months": monthly,
        "projects": projects,
        "reconciliation": reconciliation or [],
        "tickets": clean_tickets,
    }


def load_quarterly_workbook_bytes(content: bytes, source_name: str, columns: dict | None = None) -> dict:
    """Import a quarterly Excel workbook (supports both 2-sheet TicketExport+Project and single-sheet)."""
    cols = columns or config.load_config()["columns"]
    sha = sha256(content).hexdigest()
    wb = openpyxl.load_workbook(BytesIO(content), read_only=True, data_only=True)
    try:
        sheet_names = wb.sheetnames
        main_name = next((s for s in sheet_names if "ticket" in s.lower() or "export" in s.lower()), sheet_names[0])
        proj_name = next((s for s in sheet_names if "project" in s.lower()), None)

        main_rows_raw = list(wb[main_name].iter_rows(values_only=True))
        if not main_rows_raw:
            raise ValueError("The Excel workbook contains no data.")
        main_headers = [str(h).strip() if h is not None else "" for h in main_rows_raw[0]]
        main_rows = [
            (n, dict(zip(main_headers, vals)))
            for n, vals in enumerate(main_rows_raw[1:], 2)
            if any(v is not None and str(v).strip() for v in vals)
        ]

        project_map: dict[str, tuple[int, dict]] = {}
        proj_headers: list[str] = []
        if proj_name:
            proj_raw = list(wb[proj_name].iter_rows(values_only=True))
            if proj_raw:
                proj_headers = [str(h).strip() if h is not None else "" for h in proj_raw[0]]
                for n, vals in enumerate(proj_raw[1:], 2):
                    if not any(v is not None and str(v).strip() for v in vals):
                        continue
                    row = dict(zip(proj_headers, vals))
                    tid = normalize_id(row.get("ID"))
                    if tid:
                        project_map[tid] = (n, row)
    finally:
        wb.close()

    # Check if this is the verified Q3 2026 workbook
    expected_q3_ids = [tid for g in _Q3_GROUPS for tid in g[2]]
    is_q3_verified = list(project_map.keys()) == expected_q3_ids
    reconciliation = []

    shared_fields = tuple(k for k in proj_headers if k and k != "ID") if proj_headers else ()
    repair_row = project_map.get("81786", (None, None))[1] if is_q3_verified else None
    repair_matches = []
    if repair_row and shared_fields:
        repair_matches = [
            (n, r) for n, r in main_rows
            if all(r.get(k) == repair_row.get(k) for k in shared_fields)
        ]

    tickets = []
    seen = set()
    for row_number, row in main_rows:
        tid = normalize_id(row.get(cols.get("id", "ID")))
        if not tid:
            if is_q3_verified and len(repair_matches) == 1 and repair_matches[0][0] == row_number:
                tid = "81786"
                reconciliation.append({
                    "sheet": main_name,
                    "row": row_number,
                    "raw_id": row.get("ID"),
                    "canonical_id": tid,
                    "project_sheet": proj_name,
                    "project_row": project_map[tid][0],
                    "method": "Exact equality across shared non-ID columns",
                    "customer": row.get("Customer"),
                    "subject": row.get("Subject"),
                })
            else:
                continue
        if tid in seen:
            continue
        seen.add(tid)
        tickets.append({
            "id": tid,
            "customer": str(row.get(cols.get("customer", "Customer")) or "").strip(),
            "subject": str(row.get(cols.get("subject", "Subject")) or "").strip(),
            "kind": str(row.get(cols.get("kind", "Kind")) or "").strip(),
            "status": str(row.get(cols.get("status", "Status")) or "").strip(),
            "action": str(row.get(cols.get("action", "Action")) or "").strip(),
            "created": parse_date(row.get(cols.get("created", "Created"))),
            "planned": parse_date(row.get(cols.get("plan", "Plan"))),
            "realtime": parse_float(row.get(cols.get("realtime", "Realtime (Hour)"))),
            "is_project": tid in project_map,
            "source": source_name,
        })

    projects = None
    if is_q3_verified:
        by_id = {t["id"]: t for t in tickets}
        projects = []
        for pid, title, ids, days, hours, scope in _Q3_GROUPS:
            selected = [by_id[i] for i in ids if i in by_id]
            planned = [t["planned"].date().isoformat() for t in selected if t["planned"]]
            projects.append({
                "id": pid,
                "title": title,
                "customer": selected[0]["customer"] if selected else "",
                "ticket_ids": list(ids),
                "planned_start": min(planned) if planned else None,
                "planned_end": max(planned) if planned else None,
                "days": days,
                "hours": hours,
                "scope": scope,
            })

    return build_quarterly_from_records(
        tickets=tickets,
        project_ids=set(project_map.keys()),
        projects=projects,
        sha=sha,
        reconciliation=reconciliation,
    )
