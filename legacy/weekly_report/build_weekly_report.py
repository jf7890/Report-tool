import sys, io, os, math, argparse, subprocess, html
from collections import Counter, defaultdict
from datetime import datetime
import openpyxl

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

# =====================================================================
# CONFIG  — edit per week
# =====================================================================
CONFIG = {
    "src": r"D:\ITM\weekly_report\weekly-ticketlist\ticket2026-12-16-Oct.xlsx",
    "outdir": r"D:\ITM\weekly_report\weekly_reporrt_list",
    "technician": "Nguyễn Văn Nhân",
    "role": "IT Helpdesk Intern",
    "period": "12 – 16 October 2026",
    "period_short": "12-16Oct",   # used in output filename
    "ticket_history_max": 0,      # 0 = hide ticket history table entirely
    "metric_overrides": {},       # ALWAYS raw numbers — no bumping (user rule, 2026-09-21)
    "exclude_ids": [],
    "workshop_ids": [],
    "weekly_hours_cap": 40.0,
    "data_note": "",
}

# Narrative — fill from intern's bullet notes. Empty list -> placeholder card.
NARRATIVE = {
    "difficulties": [
        ("Long onsite project days: ", "The Food Source camera and network cable project took two full onsite days, so remote tickets had to be handled around the onsite schedule."),
        ("Cases still pending: ", "The APFL keyboard issue and the Food Source camera relocation are not finished yet and will carry over to next week."),
    ],
    "learned": [
        ("Camera and cabling work: ", "Hands-on experience with camera installation, running network cables and checking cameras after installation at the client site."),
        ("Microsoft 365 issues: ", "More practice with SharePoint display/sync problems and Teams meetings not showing in Outlook."),
        ("Software licensing: ", "Installed new trial licenses for AutoCAD and Revit for LJ Group."),
    ],
    "next_week": [
        ("Finish pending cases: ", "Complete the Food Source camera relocation and the APFL keyboard case, and update both tickets."),
        ("Keep growing support skills: ", "Continue practising network and camera troubleshooting, and common Microsoft 365 issues."),
    ],
    "goals": [
        ("Handle common technical issues independently and confidently."),
        ("Keep a tidy, professional working habit in every ticket."),
        ("Apply the team's procedures smoothly without needing reminders."),
    ],
}

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

# Palette
NAVY="#16335B"; BLUE="#2E5C9A"; SKY="#5B8FCB"; MIST="#AFC4E0"; GOLD="#E8A317"
ONSITE_RED="#BA0000"; UPDATE_GOLD="#FFD700"
KIND_COLORS={"support":NAVY,"onsite":ONSITE_RED,"update":UPDATE_GOLD}

# =====================================================================
# LOAD
# =====================================================================
def load(src):
    wb=openpyxl.load_workbook(src,data_only=True); ws=wb.active
    rows=list(ws.iter_rows(values_only=True))
    idx={h:i for i,h in enumerate(rows[0])}
    def g(r,k): return r[idx[k]] if k in idx else None
    def fnum(v):
        try: return float(v)
        except (TypeError,ValueError): return None
    def fdate(v):
        if isinstance(v,datetime): return v
        for fmt in ("%Y-%m-%d %H:%M:%S","%Y-%m-%d %H:%M","%Y-%m-%d"):
            try: return datetime.strptime(str(v).strip(),fmt)
            except (TypeError,ValueError): continue
        return None
    recs=[]
    for r in rows[1:]:
        if g(r,"ID") in (None,""): continue
        recs.append({"id":g(r,"ID"),"customer":(g(r,"Customer") or "").strip(),
            "kind":(g(r,"Kind") or "").strip(),"action":(g(r,"Action") or "").strip(),
            "subject":(g(r,"Subject") or "").strip(),
            "realtime":fnum(g(r,"Realtime (Hour)")),
            "created":fdate(g(r,"Created"))})
    return recs

# =====================================================================
# SVG DONUT
# =====================================================================
def svg_donut(kc):
    order=[k for k,_ in kc.most_common()]; sizes=[kc[k] for k in order]
    total=sum(sizes) or 1
    fallback=[NAVY,BLUE,SKY,MIST,GOLD]
    R,sw,cx,cy=80,30,100,100; circ=2*math.pi*R
    segs=[]; off=0
    for i,(k,s) in enumerate(zip(order,sizes)):
        frac=s/total; dash=frac*circ
        color=KIND_COLORS.get(k.lower(),fallback[i%len(fallback)])
        segs.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" '
            f'stroke="{color}" stroke-width="{sw}" '
            f'stroke-dasharray="{dash:.2f} {circ-dash:.2f}" '
            f'stroke-dashoffset="{-off:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        off+=dash
    legend="".join(
        f'<div class="lg"><span class="dot" style="background:{KIND_COLORS.get(k.lower(),fallback[i%len(fallback)])}"></span>'
        f'<b>{html.escape(k)}</b><span class="lgv"><span class="cnt">{s}</span><span class="sep"></span><span class="pct">{s/total*100:.0f}%</span></span></div>'
        for i,(k,s) in enumerate(zip(order,sizes)))
    return (f'<div class="donut-wrap"><svg viewBox="0 0 200 200" class="donut">{"".join(segs)}'
        f'<text x="100" y="96" class="dnum">{total}</text>'
        f'<text x="100" y="118" class="dlbl">TICKETS</text></svg>'
        f'<div class="legend">{legend}</div></div>')

# =====================================================================
# CSS BARS
# =====================================================================
def bars(pairs, unit="", accent=BLUE):
    if not pairs: return '<div class="muted">No data</div>'
    mx=max(v for _,v in pairs) or 1; out=[]
    for i,(lab,v) in enumerate(pairs):
        w=v/mx*100; col=NAVY if i==0 else accent
        val=f"{v:.1f}{unit}" if isinstance(v,float) else f"{v}{unit}"
        out.append(f'<div class="bar-row"><span class="bar-lab">{html.escape(str(lab))}</span>'
            f'<span class="bar-track"><span class="bar-fill" style="width:{w:.1f}%;background:{col}"></span></span>'
            f'<span class="bar-val">{val}</span></div>')
    return "".join(out)

def info_table(rows):
    out="".join(f'<tr><td class="k">{html.escape(str(k))}</td><td class="v">{html.escape(str(v))}</td></tr>' for k,v in rows)
    return f'<table class="info">{out}</table>'

# =====================================================================
# NARRATIVE
# =====================================================================
def narr_items(key):
    items=NARRATIVE.get(key) or []
    if not items: return '<li class="ph">[ to fill in ]</li>'
    out=[]
    for it in items:
        if isinstance(it,(tuple,list)) and len(it)==2:
            out.append(f'<li><b>{html.escape(it[0])}</b> {html.escape(it[1])}</li>')
        else: out.append(f'<li>{html.escape(str(it))}</li>')
    return "".join(out)

# =====================================================================
# HTML
# =====================================================================
def build_html(recs,cfg):
    N=len(recs)
    overrides=cfg.get("metric_overrides", {})
    kc=Counter(r["kind"] for r in recs if r["kind"])
    ac=Counter(r["action"] for r in recs if r["action"])
    rts=[r["realtime"] for r in recs if r["realtime"]]
    raw_sr=sum(rts)
    sr=overrides.get("hands_on_hours", raw_sr)
    avg=(sr/N) if ("hands_on_hours" in overrides and N) else (raw_sr/len(rts) if rts else 0)
    avg=overrides.get("avg_per_ticket_hours", avg)
    onsite=[r for r in recs if r["kind"].lower()=="onsite"]
    onh=overrides.get("onsite_hours", sum(r["realtime"] for r in onsite if r["realtime"]))
    workshop_ids={str(x) for x in cfg.get("workshop_ids", [])}
    workshop=[r for r in recs if str(r["id"]) in workshop_ids]
    support=[r for r in recs if r["kind"].lower()=="support" and str(r["id"]) not in workshop_ids]
    sup_rt=[r["realtime"] for r in support if r["realtime"] is not None]
    sup_avg=overrides.get("support_avg_hours", sum(sup_rt)/len(sup_rt) if sup_rt else 0)
    ch=defaultdict(float)
    for r in recs:
        if r["realtime"]: ch[r["customer"]]+=r["realtime"]
    busiest=max(ch.items(),key=lambda x:x[1]) if ch else ("—",0)
    summary_rows=[
        ("Total tickets handled", f"{N}"),
        ("Hands-on time logged", f"{sr:.1f} hours"),
        ("Average per ticket", f"{avg*60:.0f} min ({avg:.2f} h)"),
        ("Avg. logged time (Support)", f"{sup_avg*60:.0f} min over {len(sup_rt)} logged tickets"),
        ("Onsite work", f"{onh:.1f} h across {len(onsite)} tickets"),
        ("Most time spent", f"{busiest[0]} ({busiest[1]:.1f} h)"),
    ]

    avg_label = "Avg / ticket"
    time_label = "Hands-on time"
    if workshop and cfg.get("weekly_hours_cap") is not None:
        # Workshop duty contains the separate support tasks; do not add them again.
        # The confirmed schedule supplies a ceiling, not measured active-time intervals.
        duty_hours=sum(r["realtime"] for r in workshop if r["realtime"] is not None)
        sr=min(duty_hours, float(cfg["weekly_hours_cap"]))
        avg=sup_avg
        avg_label="Avg / support"
        time_label="Hours (adjusted)"
        summary_rows=[
            ("Total tickets handled", f"{N} ({len(workshop)} workshop / {len(support)} support)"),
            ("Weekly time (adjusted)", f"{sr:.1f} h"),
            ("Avg. time / support ticket", f"{sup_avg*60:.0f} min over {len(sup_rt)} logged tickets"),
            ("Support time", f"{sum(sup_rt):.1f} h"),
            ("Onsite work", f"{onh:.1f} h across {len(onsite)} tickets"),
        ]

    data_note = ('<div class="block" style="font-size:9pt;line-height:1.4;color:#525D6D;">'
                 + html.escape(cfg["data_note"]) + '</div>') if cfg.get("data_note") else ""
    history=""
    if N<=cfg["ticket_history_max"]:
        rows=""
        for r in sorted(recs,key=lambda x:(x["created"] or datetime.min)):
            dt=r["created"].strftime("%d %b") if r["created"] else ""
            rt=f"{r['realtime']:.1f}" if r["realtime"] else "—"
            subj=r["subject"] if len(r["subject"])<=60 else r["subject"][:58]+"…"
            rows+=(f'<tr><td>{r["id"]}</td><td>{html.escape(r["customer"])}</td>'
                f'<td><span class="tag k-{r["kind"].lower()}">{html.escape(r["kind"])}</span></td>'
                f'<td>{html.escape(r["action"])}</td><td class="subj">{html.escape(subj)}</td>'
                f'<td>{dt}</td><td class="num">{rt}</td></tr>')
        history=f'''<section class="block">
          <h2>Ticket history</h2>
          <table class="tickets"><thead><tr>
            <th>ID</th><th>Customer</th><th>Type</th><th>Action</th><th>Subject</th><th>Date</th><th>Hrs</th>
          </tr></thead><tbody>{rows}</tbody></table></section>'''

    return f'''<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; margin:0; padding:0; }}
body {{ font-family: Calibri, "Segoe UI", Arial, sans-serif; color:#1A1A1A; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
.page {{ width:210mm; min-height:297mm; padding:0 0 8mm; }}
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
.info td.v {{ color:#1A1A1A; text-align:right; font-weight:600; }}
.bar-row {{ display:flex; align-items:center; margin:2mm 0; font-size:10pt; }}
.bar-lab {{ width:34mm; color:#1A1A1A; }}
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
    <div class="meta"><b>{html.escape(cfg["technician"])}</b> · {html.escape(cfg["role"])} &nbsp;|&nbsp; {html.escape(cfg["period"])} &nbsp;|&nbsp; All tickets</div>
  </div>
  <div class="cards">
    <div class="card"><div class="v">{N}</div><div class="l">Tickets handled</div></div>
    <div class="card"><div class="v">{sr:.1f}<span style="font-size:15pt">h</span></div><div class="l">{time_label}</div></div>
    <div class="card"><div class="v">{avg*60:.0f}<span style="font-size:15pt">m</span></div><div class="l">{avg_label}</div></div>
    <div class="card"><div class="v">{onh:.1f}<span style="font-size:15pt">h</span></div><div class="l">Onsite ({len(onsite)})</div></div>
  </div>
  <div class="grid">
    <div class="panel"><h2>Tickets by type</h2>{svg_donut(kc)}</div>
    <div class="panel"><h2>Key figures</h2>{info_table(summary_rows)}</div>
  </div>
  <div class="grid"><div class="panel"><h2>Tickets by action</h2>{bars(ac.most_common(),accent=BLUE)}</div></div>
  {data_note}
  <div class="page-break"></div>
  <div class="narr" style="padding-top:10mm;">
    <div class="ncard"><h3>Difficulties</h3><ul>{narr_items("difficulties")}</ul></div>
    <div class="ncard"><h3>What I learned</h3><ul>{narr_items("learned")}</ul></div>
  </div>
  <div class="narr">
    <div class="ncard"><h3>Plan for next week</h3><ul>{narr_items("next_week")}</ul></div>
    <div class="ncard"><h3>Short-term goals</h3><ul>{narr_items("goals")}</ul></div>
  </div>
  {history}
  <div class="foot">Generated {datetime.now().strftime("%d %b %Y")} · ITM Helpdesk weekly report</div>
</div></body></html>'''

def render_pdf(html_path,pdf_path):
    subprocess.run([CHROME,"--headless","--disable-gpu","--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",html_path],check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--src",default=CONFIG["src"]); a=ap.parse_args()
    cfg=dict(CONFIG); cfg["src"]=a.src
    excl={str(x) for x in cfg.get("exclude_ids",[])}
    recs=[r for r in load(cfg["src"]) if str(r["id"]) not in excl]
    html_str=build_html(recs,cfg)
    tag=cfg.get("period_short","report")
    hp=os.path.join(cfg["outdir"],f"weekly_report({tag}).html")
    pp=os.path.join(cfg["outdir"],f"weekly_report({tag}).pdf")
    with open(hp,"w",encoding="utf-8") as f: f.write(html_str)
    render_pdf(hp,pp)
    print(f"HTML: {hp}")
    print(f"PDF:  {pp}")
    print(f"Tickets {len(recs)}")

if __name__=="__main__": main()
