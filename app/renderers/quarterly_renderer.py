"""Quarterly performance report HTML/PDF & email renderer."""
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..services.metrics_service import quarterly_chart_data

APP_DIR = Path(__file__).resolve().parent.parent
ENV = Environment(
    loader=FileSystemLoader(APP_DIR / "templates" / "quarterly"),
    autoescape=select_autoescape(["html"]),
)

OUTCOMES = {
    "unassigned": "Assessment pending",
    "successful": "Successful",
    "partial": "Partially successful",
    "unsuccessful": "Unsuccessful",
}
ROLES = {
    "unassigned": "Not specified",
    "lead": "Primary On-site Technician",
    "co-lead": "Co-lead",
    "contributor": "Contributor",
}


def report_html(state: dict) -> str:
    edit = state["editable"]
    source = state["source"]
    source_projects = {p["id"]: p for p in source.get("projects", [])}
    # Ensure every editable project has a fallback origin entry
    for p in edit.get("projects", []):
        if p["id"] not in source_projects:
            source_projects[p["id"]] = {
                "id": p["id"],
                "customer": p.get("customer", ""),
                "ticket_ids": p.get("ticket_ids", []),
            }

    chart = quarterly_chart_data(source)
    draft = any(p.get("outcome") == "unassigned" for p in edit.get("projects", []))
    reflection = edit.get("reflection") or {}
    css = (
        (APP_DIR / "static" / "css" / "quarterly_report.css").read_text(encoding="utf-8")
        + "\n"
        + (APP_DIR / "static" / "css" / "quarterly_charts.css").read_text(encoding="utf-8")
    )

    period_label = edit.get("period_label") or source.get("period_label") or "Quarterly Report"
    # Extract subtitle e.g. "July–September 2026" from "Q3 2026 | July–September"
    analysis_subtitle = edit.get("analysis_subtitle") or ""
    if not analysis_subtitle:
        if "|" in period_label:
            left, right = [s.strip() for s in period_label.split("|", 1)]
            yr = "".join(ch for ch in left if ch.isdigit())[-4:]
            analysis_subtitle = f"{right} {yr}".strip() if yr and yr not in right else right
        else:
            analysis_subtitle = period_label

    return ENV.get_template("report.html").render(
        e=edit,
        s=source,
        source_projects=source_projects,
        draft=draft,
        revision=state.get("revision", 1),
        outcomes=OUTCOMES,
        roles=ROLES,
        has_reflection=any(str(v or "").strip() for v in reflection.values()),
        chart=chart,
        css=css,
        analysis_subtitle=analysis_subtitle,
        chart_period_note=f"Created date · ISO weeks · {analysis_subtitle}",
        project_days=sum(float(p.get("days") or 0) for p in edit.get("projects", [])),
        project_hours=sum(float(p.get("hours") or 0) for p in edit.get("projects", [])),
    )


def email_draft(state: dict) -> dict:
    e, s = state["editable"], state["source"]
    metrics = s.get("metrics") or {}
    parts = [
        "Dear Mr. Nhàn,",
        f"Please find attached my Quarterly Performance & Development Report for {e.get('period_label', '')}, together with the supporting ticket list.",
        f"During the quarter, I handled {metrics.get('total', 0)} tickets, including {metrics.get('nonproject', 0)} technical support and operations tickets and {metrics.get('project_tickets', 0)} tickets across {len(e.get('projects', []))} infrastructure projects.",
    ]
    if str(e.get("support_summary") or "").strip():
        parts.append("Technical support: " + e["support_summary"].strip())
    if str(e.get("project_summary") or "").strip():
        parts.append("Infrastructure projects: " + e["project_summary"].strip())
    reflection = e.get("reflection") or {}
    for key, label in [("improvements", "Development priorities"), ("goals", "Next-quarter priorities")]:
        if str(reflection.get(key) or "").strip():
            parts.append(label + ": " + reflection[key].strip())
    parts.extend([
        "I would appreciate your feedback on my performance and guidance on the areas I should prioritise next quarter.",
        f"Best regards,\n{e.get('author', '')}\n{e.get('role', '')}",
    ])
    return {
        "subject": f"{e.get('period_label', 'Quarterly')} Performance & Development Report – {e.get('author', '')}",
        "body": "\n\n".join(parts),
    }
