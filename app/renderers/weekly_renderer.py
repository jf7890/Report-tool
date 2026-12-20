"""Weekly report PDF/HTML renderer — exact approved layout from build_weekly_report.py."""
import html
from collections import Counter
from datetime import datetime

from ..services.metrics_service import weekly_metrics
from .theme import (
    BLUE, GOLD, INK, NAVY, ONSITE_RED, SKY, UPDATE_GOLD,
    bars, info_table, narrative_items, svg_donut,
)


def _resolve_weekly_numbers(recs: list[dict], meta: dict) -> dict:
    """Use ticket list metrics by default, or manual summary overrides when provided."""
    manual = meta.get("manual_summary") or {}
    if meta.get("input_mode") == "manual" or (not recs and manual):
        kinds = Counter({
            k: int(v) for k, v in (manual.get("kinds") or {}).items() if int(v or 0) > 0
        })
        actions = Counter({
            a["label"]: int(a["count"])
            for a in (manual.get("actions") or [])
            if str(a.get("label", "")).strip() and int(a.get("count") or 0) > 0
        })
        n = int(manual.get("total_tickets") or sum(kinds.values()) or 0)
        hours = float(manual.get("hours") or 0.0)
        avg = (hours / n) if n else 0.0
        onsite_count = int(manual.get("onsite_count") if manual.get("onsite_count") is not None else kinds.get("Onsite", 0))
        onsite_hours = float(manual.get("onsite_hours") or 0.0)
        support_count = int(manual.get("support_count") if manual.get("support_count") is not None else kinds.get("Support", 0))
        support_avg_min = float(manual.get("support_avg_min") or (avg * 60))
        busiest_name = str(manual.get("busiest_customer") or "—").strip() or "—"
        busiest_hours = float(manual.get("busiest_hours") or 0.0)
        return {
            "n": n,
            "kinds": kinds,
            "actions": actions,
            "hours": hours,
            "avg": avg,
            "onsite_count": onsite_count,
            "onsite_hours": onsite_hours,
            "support_count": support_count,
            "support_avg_min": support_avg_min,
            "busiest": (busiest_name, busiest_hours),
        }

    m = weekly_metrics(recs, meta.get("hours_override"))
    return {
        "n": m["n"],
        "kinds": m["kinds"],
        "actions": m["actions"],
        "hours": m["hours"],
        "avg": m["avg"],
        "onsite_count": len(m["onsite"]),
        "onsite_hours": m["onsite_hours"],
        "support_count": len(m["support"]),
        "support_avg_min": m["support_avg"] * 60,
        "busiest": m["busiest"],
    }


def build_html(recs: list[dict], meta: dict) -> str:
    m = _resolve_weekly_numbers(recs, meta)
    narrative = meta.get("narrative") or {}
    n, hours, avg = m["n"], m["hours"], m["avg"]

    summary_rows = [
        ("Total tickets handled", f"{n}"),
        ("Hands-on time logged", f"{hours:.1f} hours"),
        ("Average per ticket", f"{avg * 60:.0f} min ({avg:.2f} h)"),
        ("Avg. resolution (Support)", f"{m['support_avg_min']:.0f} min over {m['support_count']} tickets"),
        ("Onsite work", f"{m['onsite_hours']:.1f} h across {m['onsite_count']} tickets"),
        ("Most time spent", f"{m['busiest'][0]} ({m['busiest'][1]:.1f} h)"),
    ]

    history = ""
    limit = int(meta.get("ticket_history_max") or 0)
    if limit and recs and len(recs) <= limit:
        rows = ""
        for r in sorted(recs, key=lambda x: (x.get("created") or datetime.min)):
            created = r.get("created")
            dt = created.strftime("%d %b") if isinstance(created, datetime) else str(created or "")
            rt = f"{float(r['realtime']):.1f}" if r.get("realtime") is not None else "—"
            subj_raw = str(r.get("subject", ""))
            subj = subj_raw if len(subj_raw) <= 60 else subj_raw[:58] + "…"
            kind_str = str(r.get("kind", ""))
            rows += (
                f'<tr><td>{html.escape(str(r.get("id", "")))}</td>'
                f'<td>{html.escape(str(r.get("customer", "")))}</td>'
                f'<td><span class="tag k-{html.escape(kind_str.lower())}">{html.escape(kind_str)}</span></td>'
                f'<td>{html.escape(str(r.get("action", "")))}</td>'
                f'<td class="subj">{html.escape(subj)}</td>'
                f'<td>{html.escape(dt)}</td><td class="num">{rt}</td></tr>'
            )
        history = f'''<section class="block">
          <h2>Ticket history</h2>
          <table class="tickets"><thead><tr>
            <th>ID</th><th>Customer</th><th>Type</th><th>Action</th><th>Subject</th><th>Date</th><th>Hrs</th>
          </tr></thead><tbody>{rows}</tbody></table></section>'''

    return f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Weekly Report — {html.escape(meta.get("period", ""))}</title><style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; margin:0; padding:0; }}
body {{ font-family: Calibri, "Segoe UI", Arial, sans-serif; color:{INK}; background:#fff; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
.page {{ width:210mm; min-height:297mm; padding:0 0 8mm; margin:0 auto; background:#fff; }}
.hero {{ background:linear-gradient(120deg,{NAVY} 0%,{BLUE} 70%,{SKY} 100%); color:#fff; padding:10mm 14mm 8mm; position:relative; }}
.hero .ey {{ font-size:10pt; letter-spacing:3px; color:{GOLD}; font-weight:700; }}
.hero h1 {{ font-size:26pt; font-weight:800; margin:2px 0 4px; letter-spacing:.3px; }}
.hero .meta {{ font-size:10.5pt; opacity:.92; }}
.hero .meta b {{ font-weight:700; }}
.cards {{ display:flex; gap:5mm; padding:6mm 14mm 3mm; }}
.card {{ flex:1; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:5mm 4mm; text-align:center; box-shadow:0 2px 6px rgba(22,51,91,.06); }}
.card .v {{ font-size:24pt; font-weight:800; color:{NAVY}; line-height:1; }}
.card .l {{ font-size:9pt; color:#6B7686; margin-top:4px; font-weight:600; text-transform:uppercase; letter-spacing:.5px; }}
.grid {{ display:flex; gap:5mm; padding:3mm 14mm; }}
.panel {{ flex:1; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:5mm; }}
.panel h2, .block h2 {{ font-size:12.5pt; color:{NAVY}; font-weight:800; margin-bottom:4mm; }}
.donut-wrap {{ display:flex; align-items:center; gap:3mm; }}
.donut {{ width:34mm; height:34mm; flex-shrink:0; }}
.dnum {{ font-size:30px; font-weight:800; fill:{NAVY}; text-anchor:middle; }}
.dlbl {{ font-size:10px; fill:#8A93A0; text-anchor:middle; font-weight:700; letter-spacing:1px; }}
.legend {{ flex:1; min-width:0; }}
.lg {{ display:flex; align-items:center; margin:2mm 0; font-size:10pt; white-space:nowrap; }}
.dot {{ width:11px; height:11px; border-radius:3px; margin-right:7px; flex-shrink:0; }}
.lg b {{ color:{NAVY}; font-weight:700; }}
.lgv {{ margin-left:auto; padding-left:5mm; display:flex; align-items:center; white-space:nowrap; }}
.cnt {{ color:{NAVY}; font-weight:800; font-size:11pt; line-height:1; }}
.sep {{ width:1.5px; height:11px; background:#C9D3E2; margin:0 2.2mm; border-radius:1px; }}
.pct {{ color:#6B7686; font-weight:600; font-size:9.5pt; line-height:1; }}
.info {{ width:100%; border-collapse:collapse; font-size:10pt; }}
.info tr {{ border-bottom:1px solid #EDF1F7; }}
.info tr:last-child {{ border-bottom:none; }}
.info td {{ padding:2.6mm 1mm; vertical-align:top; }}
.info td.k {{ color:{NAVY}; font-weight:700; width:52%; }}
.info td.v {{ color:{INK}; text-align:right; font-weight:600; }}
.bar-row {{ display:flex; align-items:center; margin:2mm 0; font-size:10pt; }}
.bar-lab {{ width:34mm; color:{INK}; }}
.bar-track {{ flex:1; height:9px; background:#EDF1F7; border-radius:5px; overflow:hidden; }}
.bar-fill {{ display:block; height:100%; border-radius:5px; }}
.bar-val {{ width:13mm; text-align:right; font-weight:700; color:{NAVY}; }}
.page-break {{ page-break-before:always; break-before:page; }}
.narr {{ display:flex; gap:7mm; padding:3mm 14mm; }}
.ncard {{ flex:1; background:#F7F9FC; border-left:4px solid {GOLD}; border-radius:8px; padding:6mm 7mm; }}
.ncard h3 {{ font-size:12pt; color:{NAVY}; font-weight:800; margin-bottom:3mm; }}
.ncard ul {{ list-style:none; }}
.ncard li {{ font-size:10.5pt; line-height:1.5; margin:2.5mm 0; padding-left:4mm; position:relative; }}
.ncard li:before {{ content:"›"; position:absolute; left:0; color:{GOLD}; font-weight:800; }}
.ncard li.ph {{ color:#A8B0BD; font-style:italic; }}
.block {{ padding:4mm 14mm; }}
table.tickets {{ width:100%; border-collapse:collapse; font-size:9pt; }}
table.tickets th {{ background:{NAVY}; color:#fff; padding:3mm 2mm; text-align:left; font-weight:700; }}
table.tickets th:first-child {{ border-radius:6px 0 0 0; }}
table.tickets th:last-child {{ border-radius:0 6px 0 0; }}
table.tickets td {{ padding:2.2mm 2mm; border-bottom:1px solid #EDF1F7; }}
table.tickets tr:nth-child(even) td {{ background:#F7F9FC; }}
.subj {{ color:#444; }}
.num {{ text-align:right; font-weight:700; color:{NAVY}; }}
.tag {{ padding:1px 7px; border-radius:10px; font-size:8pt; font-weight:700; color:#fff; }}
.k-support {{ background:{NAVY}; }} .k-onsite {{ background:{ONSITE_RED}; }} .k-update {{ background:{UPDATE_GOLD}; color:{NAVY}; }}
.muted {{ color:#A8B0BD; font-style:italic; }}
.foot {{ text-align:center; font-size:8.5pt; color:#A8B0BD; padding:4mm 14mm 0; }}
</style></head><body><div class="page">
  <div class="hero">
    <div class="ey">ITM MANAGEMENT · IT HELPDESK</div>
    <h1>Weekly Activity Report</h1>
    <div class="meta"><b>{html.escape(meta.get("technician", ""))}</b> · {html.escape(meta.get("role", ""))} &nbsp;|&nbsp; {html.escape(meta.get("period", ""))} &nbsp;|&nbsp; All tickets</div>
  </div>
  <div class="cards">
    <div class="card"><div class="v">{n}</div><div class="l">Tickets handled</div></div>
    <div class="card"><div class="v">{hours:.1f}<span style="font-size:15pt">h</span></div><div class="l">Hands-on time</div></div>
    <div class="card"><div class="v">{avg * 60:.0f}<span style="font-size:15pt">m</span></div><div class="l">Avg / ticket</div></div>
    <div class="card"><div class="v">{m["onsite_hours"]:.1f}<span style="font-size:15pt">h</span></div><div class="l">Onsite ({m["onsite_count"]})</div></div>
  </div>
  <div class="grid">
    <div class="panel"><h2>Tickets by type</h2>{svg_donut(m["kinds"])}</div>
    <div class="panel"><h2>Key figures</h2>{info_table(summary_rows)}</div>
  </div>
  <div class="grid"><div class="panel"><h2>Tickets by action</h2>{bars(m["actions"].most_common(), accent=BLUE)}</div></div>
  <div class="page-break"></div>
  <div class="narr" style="padding-top:10mm;">
    <div class="ncard"><h3>Difficulties</h3><ul>{narrative_items(narrative.get("difficulties"))}</ul></div>
    <div class="ncard"><h3>What I learned</h3><ul>{narrative_items(narrative.get("learned"))}</ul></div>
  </div>
  <div class="narr">
    <div class="ncard"><h3>Plan for next week</h3><ul>{narrative_items(narrative.get("next_week"))}</ul></div>
    <div class="ncard"><h3>Short-term goals</h3><ul>{narrative_items(narrative.get("goals"))}</ul></div>
  </div>
  {history}
  <div class="foot">Generated {datetime.now().strftime("%d %b %Y")} · ITM Helpdesk weekly report</div>
</div></body></html>'''
