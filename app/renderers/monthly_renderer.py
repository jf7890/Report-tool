"""Monthly report PDF/HTML renderer — exact approved layout from build_monthly_report_*.py."""
import html
from collections import Counter
from datetime import datetime

from .theme import (
    BLUE, GOLD, INK, MUTED, NAVY, SKY,
    bars, info_table, narrative_items, svg_donut, svg_line_graph,
)


def build_html(recs: list[dict], meta: dict) -> str:
    trend = meta.get("trend") or []
    narrative = meta.get("narrative") or {}
    manual = meta.get("manual_summary") or {}

    use_manual = meta.get("input_mode") == "manual" or (not recs and bool(manual))

    if use_manual:
        kinds = Counter({
            k: int(v) for k, v in (manual.get("kinds") or {}).items() if int(v or 0) > 0
        })
        actions = Counter({
            a["label"]: int(a["count"])
            for a in (manual.get("actions") or [])
            if str(a.get("label", "")).strip() and int(a.get("count") or 0) > 0
        })
        n = sum(int(x.get("tickets", 0)) for x in trend) if trend else int(manual.get("total_tickets") or sum(kinds.values()) or 0)
        hours = sum(float(x.get("hours", 0)) for x in trend) if trend else float(manual.get("hours") or 0.0)
        avg = (hours / n) if n else 0.0
        onsite_count = int(manual.get("onsite_count") if manual.get("onsite_count") is not None else kinds.get("Onsite", 0))
        onsite_hours = float(manual.get("onsite_hours") or 0.0)
        support_count = int(manual.get("support_count") if manual.get("support_count") is not None else kinds.get("Support", 0))
        sup_avg_min = float(manual.get("support_avg_min") or (avg * 60))
        update_count = int(manual.get("update_count") if manual.get("update_count") is not None else kinds.get("Update", 0))
    else:
        n = sum(int(x.get("tickets", 0)) for x in trend) if trend else len(recs)
        hours = sum(float(x.get("hours", 0)) for x in trend)
        if not trend:
            hours = sum(float(r["realtime"]) for r in recs if r.get("realtime"))
        avg = hours / n if n else 0.0

        onsite = [r for r in recs if (r.get("kind") or "").lower() == "onsite"]
        support = [r for r in recs if (r.get("kind") or "").lower() == "support"]
        update = [r for r in recs if (r.get("kind") or "").lower() == "update"]
        kinds = Counter(r["kind"] for r in recs if r.get("kind"))
        actions = Counter(r["action"] for r in recs if r.get("action"))
        sup_rt = [float(r["realtime"]) for r in support if r.get("realtime")]
        sup_avg_min = ((sum(sup_rt) / len(sup_rt)) if sup_rt else 0.0) * 60
        onsite_count = len(onsite)
        onsite_hours = sum(float(r["realtime"]) for r in onsite if r.get("realtime"))
        support_count = len(support)
        update_count = len(update)

    summary_rows = [
        ("Total tickets handled", f"{n}"),
        ("Hands-on time logged", f"{hours:.1f} hours"),
        ("Average per ticket", f"{avg * 60:.0f} min ({avg:.2f} h)"),
        ("Avg. resolution (Support)", f"{sup_avg_min:.0f} min over {support_count} tickets"),
        ("Onsite work", f"{onsite_hours:.1f} h across {onsite_count} tickets"),
        ("Internal updates/reports", f"{update_count} tickets"),
    ]

    month_word = (meta.get("period") or "").split(" ")[0]

    return f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Monthly Report — {html.escape(meta.get("period", ""))}</title><style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing:border-box; margin:0; padding:0; }}
body {{ font-family: Calibri, "Segoe UI", Arial, sans-serif; color:{INK}; background:#fff; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
.page {{ width:210mm; min-height:297mm; padding:0 0 12mm; margin:0 auto; background:#fff; }}
.hero {{ background:linear-gradient(120deg,{NAVY} 0%,{BLUE} 70%,{SKY} 100%); color:#fff; padding:13mm 14mm 11mm; }}
.hero .ey {{ font-size:11pt; letter-spacing:3px; color:{GOLD}; font-weight:700; }}
.hero h1 {{ font-size:30pt; font-weight:800; margin:3px 0 6px; letter-spacing:.3px; }}
.hero .meta {{ font-size:11.5pt; opacity:.92; }}
.cards {{ display:flex; gap:7mm; padding:9mm 14mm 4mm; }}
.card {{ flex:1; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:7mm 5mm; text-align:center; box-shadow:0 2px 6px rgba(22,51,91,.06); }}
.card .v {{ font-size:27pt; font-weight:800; color:{NAVY}; line-height:1; }}
.card .l {{ font-size:9.5pt; color:{MUTED}; margin-top:5px; font-weight:600; text-transform:uppercase; letter-spacing:.5px; }}
.grid {{ display:flex; gap:7mm; padding:4mm 14mm; }}
.panel {{ flex:1; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:6mm; }}
.panel h2, .chart-head h2 {{ font-size:13.5pt; color:{NAVY}; font-weight:800; }}
.donut-wrap {{ display:flex; align-items:center; gap:4mm; }}
.donut {{ width:38mm; height:38mm; flex-shrink:0; }}
.dnum {{ font-size:34px; font-weight:800; fill:{NAVY}; text-anchor:middle; }}
.dlbl {{ font-size:11px; fill:#8A93A0; text-anchor:middle; font-weight:700; letter-spacing:1px; }}
.legend {{ flex:1; min-width:0; }}
.lg {{ display:flex; align-items:center; margin:3mm 0; font-size:11pt; white-space:nowrap; }}
.dot {{ width:11px; height:11px; border-radius:3px; margin-right:7px; flex-shrink:0; }}
.lg b {{ color:{NAVY}; font-weight:700; }}
.lgv {{ margin-left:auto; padding-left:5mm; display:flex; align-items:center; white-space:nowrap; }}
.cnt {{ color:{NAVY}; font-weight:800; font-size:11pt; line-height:1; }}
.sep {{ width:1.5px; height:11px; background:#C9D3E2; margin:0 2.2mm; border-radius:1px; }}
.pct {{ color:{MUTED}; font-weight:600; font-size:9.5pt; line-height:1; }}
.info {{ width:100%; border-collapse:collapse; font-size:10.5pt; margin-top:4mm; }}
.info tr {{ border-bottom:1px solid #EDF1F7; }}
.info tr:last-child {{ border-bottom:none; }}
.info td {{ padding:2.6mm 1mm; vertical-align:top; }}
.info td.k {{ color:{NAVY}; font-weight:700; width:52%; }}
.info td.v {{ text-align:right; font-weight:600; }}
.bar-row {{ display:flex; align-items:center; margin:2.1mm 0; font-size:10pt; }}
.bar-lab {{ width:34mm; color:{INK}; }}
.bar-track {{ flex:1; height:8px; background:#EDF1F7; border-radius:5px; overflow:hidden; }}
.bar-fill {{ display:block; height:100%; border-radius:5px; }}
.bar-val {{ width:13mm; text-align:right; font-weight:700; color:{NAVY}; }}
.chart-card {{ margin:4mm 14mm; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:5mm 6mm 3mm; }}
.chart-head {{ display:flex; align-items:center; justify-content:space-between; margin-bottom:2mm; }}
.chart-legend {{ display:flex; gap:7mm; font-size:10pt; color:{MUTED}; font-weight:600; }}
.chart-legend i {{ display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:5px; vertical-align:-1px; }}
.line-chart {{ width:100%; height:auto; display:block; }}
.axis-label {{ font-size:10px; fill:{MUTED}; }}
.axis-label.small {{ font-size:9px; fill:#8A93A0; }}
.point-label {{ font-size:10px; fill:{INK}; font-weight:700; }}
.page2 {{ page-break-before:always; break-before:page; padding-top:8mm; }}
.action-panel {{ margin:0 14mm 4mm; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:5mm 6mm; page-break-inside:avoid; }}
.action-panel h2 {{ font-size:13.5pt; color:{NAVY}; font-weight:800; margin-bottom:3mm; }}
.narr {{ display:flex; gap:7mm; padding:3mm 14mm; page-break-inside:avoid; }}
.ncard {{ flex:1; background:#F7F9FC; border-left:4px solid {GOLD}; border-radius:8px; padding:4mm 6mm; }}
.ncard h3 {{ font-size:11.5pt; color:{NAVY}; font-weight:800; margin-bottom:2mm; }}
.ncard ul {{ list-style:none; }}
.ncard li {{ font-size:10pt; line-height:1.38; margin:1.4mm 0; padding-left:5mm; position:relative; }}
.ncard li:before {{ content:"›"; position:absolute; left:0; color:{GOLD}; font-weight:800; }}
.ncard li.ph {{ color:#A8B0BD; font-style:italic; }}
.muted {{ color:#A8B0BD; font-style:italic; }}
.foot {{ text-align:center; font-size:8.5pt; color:#A8B0BD; padding:5mm 14mm 0; }}
</style></head><body><div class="page">
  <div class="hero">
    <div class="ey">ITM MANAGEMENT · IT HELPDESK</div>
    <h1>Monthly Activity Report</h1>
    <div class="meta"><b>{html.escape(meta.get("technician", ""))}</b> · {html.escape(meta.get("role", ""))} &nbsp;|&nbsp; {html.escape(meta.get("period", ""))} &nbsp;|&nbsp; All {html.escape(month_word)} tickets</div>
  </div>
  <div class="cards">
    <div class="card"><div class="v">{n}</div><div class="l">Tickets handled</div></div>
    <div class="card"><div class="v">{hours:.1f}<span style="font-size:15pt">h</span></div><div class="l">Hands-on time</div></div>
    <div class="card"><div class="v">{avg * 60:.0f}<span style="font-size:15pt">m</span></div><div class="l">Avg / ticket</div></div>
    <div class="card"><div class="v">{onsite_count}</div><div class="l">Onsite tickets</div></div>
  </div>
  {svg_line_graph(trend)}
  <div class="grid">
    <div class="panel"><h2>Tickets by type</h2>{svg_donut(kinds)}</div>
    <div class="panel"><h2>Key figures</h2>{info_table(summary_rows)}</div>
  </div>
  <div class="page2">
    <div class="action-panel"><h2>Tickets by action</h2>{bars(actions.most_common(), accent=BLUE)}</div>
    <div class="narr">
      <div class="ncard"><h3>Monthly Overview</h3><ul>{narrative_items(narrative.get("overview"))}</ul></div>
      <div class="ncard"><h3>What I learned</h3><ul>{narrative_items(narrative.get("learned"))}</ul></div>
    </div>
    <div class="narr">
      <div class="ncard"><h3>Plan for next month</h3><ul>{narrative_items(narrative.get("next_month"))}</ul></div>
    </div>
  </div>
  <div class="foot">Generated {datetime.now().strftime("%d %b %Y")} · ITM Helpdesk monthly report</div>
</div></body></html>'''
