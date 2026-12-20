import sys, io, os, math, subprocess, html
from collections import Counter
from datetime import datetime
import openpyxl

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

# =====================================================================
# CONFIG — Monthly Report July 2026
# =====================================================================
CONFIG = {
    "outdir": r"D:\ITM\weekly_report\monthly_report",
    "technician": "Nguyễn Văn Nhân",
    "role": "IT Helpdesk Intern",
    "period": "July 2026",
    "ticket_files": [
        r"D:\ITM\weekly_report\weekly-ticketlist\ticket2020_3.xlsx",
        r"D:\ITM\weekly_report\weekly-ticketlist\ticket2020_10.xlsx",
        r"D:\ITM\weekly_report\weekly-ticketlist\ticket2020_17.xlsx",
        r"D:\ITM\weekly_report\weekly-ticketlist\ticket2020_27.xlsx",
        r"D:\ITM\weekly_report\weekly-ticketlist\ticket2026_27-31July.xlsx",
    ],
}

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

NAVY="#16335B"; BLUE="#2E5C9A"; SKY="#5B8FCB"; MIST="#AFC4E0"; GOLD="#E8A317"
ONSITE_RED="#BA0000"; UPDATE_GOLD="#FFD700"
KIND_COLORS={"Support":NAVY,"Onsite":ONSITE_RED,"Update":UPDATE_GOLD}
INK="#1A1A1A"; MUTED="#6B7686"; GRID="#E7EDF5"; SURFACE="#FFFFFF"

# Manual weekly values from already-produced July weekly reports.
WEEKLY_TREND = [
    {"label": "W1\n29 Jun–3 Jul", "tickets": 14, "hours": 31.3},
    {"label": "W2\n6–10 Jul",     "tickets": 16, "hours": 26.2},
    {"label": "W3\n13–17 Jul",    "tickets": 27, "hours": 25.2},
    {"label": "W4\n20–24 Jul",    "tickets": 14, "hours": 26.0},
    {"label": "W5\n27–31 Jul",    "tickets": 16, "hours": 31.0},
]

NARRATIVE = {
    "overview": [
        ("Full attendance: ", "No late arrivals, no leave days throughout July."),
        ("Work attitude: ", "Responsible, proactive, and willing to learn new skills each week."),
        ("Support skills: ", "Improved daily troubleshooting skills: printer issues, Outlook, AutoCAD/Revit renewals, digital signatures, slow-PC diagnosis, OneDrive sync."),
        ("Onsite tasks: ", "Joined onsite work for camera installation, AP replacement, computer collection/delivery, maintenance, and patch cord cable preparation."),
        ("Hotline duty: ", "Completed first hotline shift at the end of the month after receiving training on the hotline process."),
    ],
    "learned": [
        ("PC performance optimization: ", "Learned how to check hardware specs first, optimize settings, and avoid jumping to software fixes before understanding the root cause."),
        ("Professional ticket writing: ", "Improved Reason/Resolution writing quality — more precise, clearer, and following the company standard."),
        ("Equipment installation: ", "Gained hands-on experience with camera setup, Wi-Fi AP deployment, and network cable crimping during onsite work."),
        ("Switch operation: ", "Learned how switches receive licenses and activate configurations through physical network cable connections."),
    ],
    "next_month": [
        ("Hotline proficiency: ", "Continue learning hotline duty and improve communication skills with customers."),
        ("Deeper technical support: ", "Study Outlook, VPN, SharePoint/OneDrive sync, and other common user-support techniques in more depth."),
        ("Professional consistency: ", "Maintain careful adherence to working procedures and improve working speed for onsite tasks."),
    ],
}

# =====================================================================
# DATA LOAD
# =====================================================================
def fnum(v):
    try: return float(v)
    except (TypeError, ValueError): return None

def fdate(v):
    if isinstance(v, datetime): return v
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try: return datetime.strptime(str(v).strip(), fmt)
        except (TypeError, ValueError): continue
    return None

def load_file(src):
    wb = openpyxl.load_workbook(src, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows: return []
    idx = {h:i for i,h in enumerate(rows[0])}
    def g(r,k): return r[idx[k]] if k in idx else None
    recs = []
    for r in rows[1:]:
        tid = g(r, "ID")
        if tid in (None, ""): continue
        created = fdate(g(r, "Created"))
        if not created or created.month != 7 or created.year != 2026:
            continue
        recs.append({
            "id": str(tid).strip(),
            "customer": (g(r, "Customer") or "").strip(),
            "kind": (g(r, "Kind") or "").strip(),
            "action": (g(r, "Action") or "").strip(),
            "subject": (g(r, "Subject") or "").strip(),
            "realtime": fnum(g(r, "Realtime (Hour)")),
            "created": created,
        })
    return recs

def load_all(files):
    by_id = {}
    for src in files:
        for rec in load_file(src):
            by_id[rec["id"]] = rec
    return list(by_id.values())

# =====================================================================
# VISUAL HELPERS
# =====================================================================
def narr_items(key):
    items = NARRATIVE.get(key) or []
    out=[]
    for it in items:
        if isinstance(it,(tuple,list)) and len(it)==2:
            out.append(f'<li><b>{html.escape(it[0])}</b> {html.escape(it[1])}</li>')
        else:
            out.append(f'<li>{html.escape(str(it))}</li>')
    return "".join(out)

def info_table(rows):
    out="".join(f'<tr><td class="k">{html.escape(str(k))}</td><td class="v">{html.escape(str(v))}</td></tr>' for k,v in rows)
    return f'<table class="info">{out}</table>'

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

def svg_donut(kc):
    order=[k for k,_ in kc.most_common()]; sizes=[kc[k] for k in order]
    total=sum(sizes) or 1
    fallback=[NAVY,BLUE,SKY,MIST,GOLD]
    R,sw,cx,cy=80,30,100,100; circ=2*math.pi*R
    segs=[]; off=0
    for i,(k,s) in enumerate(zip(order,sizes)):
        frac=s/total; dash=frac*circ
        color=KIND_COLORS.get(k,fallback[i%len(fallback)])
        segs.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-dasharray="{dash:.2f} {circ-dash:.2f}" stroke-dashoffset="{-off:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        off += dash
    legend="".join(
        f'<div class="lg"><span class="dot" style="background:{KIND_COLORS.get(k,fallback[i%len(fallback)])}"></span><b>{html.escape(k)}</b><span class="lgv">{s} · {s/total*100:.0f}%</span></div>'
        for i,(k,s) in enumerate(zip(order,sizes)))
    return f'<div class="donut-wrap"><svg viewBox="0 0 200 200" class="donut">{"".join(segs)}<text x="100" y="96" class="dnum">{total}</text><text x="100" y="118" class="dlbl">TICKETS</text></svg><div class="legend">{legend}</div></div>'

def svg_line_graph(weeks):
    w, h = 760, 260
    ml, mr, mt, mb = 54, 28, 24, 52
    pw, ph = w - ml - mr, h - mt - mb
    max_v = max(max(x["tickets"], x["hours"]) for x in weeks)
    max_v = math.ceil(max_v / 10) * 10
    step = max_v / 4

    def x(i):
        return ml + (pw * i / (len(weeks)-1 if len(weeks)>1 else 1))
    def y(v):
        return mt + ph - (v / max_v * ph)
    def path_for(key):
        pts = [(x(i), y(row[key])) for i,row in enumerate(weeks)]
        return "M " + " L ".join(f"{px:.1f} {py:.1f}" for px,py in pts)

    grid = []
    labels = []
    for i in range(5):
        val = step * i
        yy = y(val)
        grid.append(f'<line x1="{ml}" y1="{yy:.1f}" x2="{w-mr}" y2="{yy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        labels.append(f'<text x="{ml-12}" y="{yy+4:.1f}" text-anchor="end" class="axis-label">{val:.0f}</text>')

    xlabels = []
    dots = []
    for i,row in enumerate(weeks):
        xx=x(i)
        xlabels.append(f'<text x="{xx:.1f}" y="{h-27}" text-anchor="middle" class="axis-label">{html.escape(row["label"].split(chr(10))[0])}</text>')
        xlabels.append(f'<text x="{xx:.1f}" y="{h-12}" text-anchor="middle" class="axis-label small">{html.escape(row["label"].split(chr(10))[1])}</text>')
        dots.append(f'<circle cx="{xx:.1f}" cy="{y(row["tickets"]):.1f}" r="5" fill="{GOLD}" stroke="{SURFACE}" stroke-width="2"/><text x="{xx:.1f}" y="{y(row["tickets"])-10:.1f}" text-anchor="middle" class="point-label">{row["tickets"]}</text>')
        dots.append(f'<circle cx="{xx:.1f}" cy="{y(row["hours"]):.1f}" r="5" fill="{BLUE}" stroke="{SURFACE}" stroke-width="2"/><text x="{xx:.1f}" y="{y(row["hours"])+18:.1f}" text-anchor="middle" class="point-label">{row["hours"]:.1f}h</text>')

    return f'''
    <div class="chart-card">
      <div class="chart-head">
        <h2>Weekly Trend</h2>
        <div class="chart-legend"><span><i style="background:{GOLD}"></i>Tickets</span><span><i style="background:{BLUE}"></i>Hands-on hours</span></div>
      </div>
      <svg class="line-chart" viewBox="0 0 {w} {h}" role="img" aria-label="Monthly weekly trend chart">
        <rect x="0" y="0" width="{w}" height="{h}" fill="white"/>
        {''.join(grid)}
        <line x1="{ml}" y1="{mt}" x2="{ml}" y2="{h-mb}" stroke="#CAD6E6" stroke-width="1"/>
        <line x1="{ml}" y1="{h-mb}" x2="{w-mr}" y2="{h-mb}" stroke="#CAD6E6" stroke-width="1"/>
        {''.join(labels)}
        {''.join(xlabels)}
        <path d="{path_for('tickets')}" fill="none" stroke="{GOLD}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="{path_for('hours')}" fill="none" stroke="{BLUE}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
        {''.join(dots)}
      </svg>
    </div>'''

# =====================================================================
# HTML
# =====================================================================
def build_html(recs, cfg):
    N = len(recs)
    hours = sum(x["hours"] for x in WEEKLY_TREND)
    avg = hours / N if N else 0
    onsite = [r for r in recs if r["kind"].lower()=="onsite"]
    support = [r for r in recs if r["kind"].lower()=="support"]
    update = [r for r in recs if r["kind"].lower()=="update"]
    kc = Counter(r["kind"] for r in recs if r["kind"])
    ac = Counter(r["action"] for r in recs if r["action"])

    summary_rows = [
        ("Total tickets handled", f"{N}"),
        ("Hands-on time logged", f"{hours:.1f} hours"),
        ("Average per ticket", f"{avg*60:.0f} min ({avg:.2f} h)"),
        ("Support tickets", f"{len(support)} tickets"),
        ("Onsite work", f"{len(onsite)} tickets"),
        ("Internal updates/reports", f"{len(update)} tickets"),
    ]

    return f'''<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing:border-box; margin:0; padding:0; }}
body {{ font-family: Calibri, "Segoe UI", Arial, sans-serif; color:{INK}; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
.page {{ width:210mm; min-height:297mm; padding:0 0 12mm; }}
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
.lgv {{ margin-left:auto; padding-left:5mm; color:{MUTED}; white-space:nowrap; }}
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
.page2 {{ page-break-before:always; padding-top:8mm; }}
.action-panel {{ margin:0 14mm 4mm; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:5mm 6mm; page-break-inside:avoid; }}
.narr {{ display:flex; gap:7mm; padding:3mm 14mm; page-break-inside:avoid; }}
.ncard {{ flex:1; background:#F7F9FC; border-left:4px solid {GOLD}; border-radius:8px; padding:4mm 6mm; }}
.ncard h3 {{ font-size:11.5pt; color:{NAVY}; font-weight:800; margin-bottom:2mm; }}
.ncard ul {{ list-style:none; }}
.ncard li {{ font-size:10pt; line-height:1.38; margin:1.4mm 0; padding-left:5mm; position:relative; }}
.ncard li:before {{ content:"›"; position:absolute; left:0; color:{GOLD}; font-weight:800; }}
.foot {{ text-align:center; font-size:8.5pt; color:#A8B0BD; padding:5mm 14mm 0; }}
</style></head><body><div class="page">
  <div class="hero">
    <div class="ey">ITM MANAGEMENT · IT HELPDESK</div>
    <h1>Monthly Activity Report</h1>
    <div class="meta"><b>{html.escape(cfg["technician"])}</b> · {html.escape(cfg["role"])} &nbsp;|&nbsp; {html.escape(cfg["period"])} &nbsp;|&nbsp; All July tickets</div>
  </div>
  <div class="cards">
    <div class="card"><div class="v">{N}</div><div class="l">Tickets handled</div></div>
    <div class="card"><div class="v">{hours:.1f}<span style="font-size:15pt">h</span></div><div class="l">Hands-on time</div></div>
    <div class="card"><div class="v">{avg*60:.0f}<span style="font-size:15pt">m</span></div><div class="l">Avg / ticket</div></div>
    <div class="card"><div class="v">{len(onsite)}</div><div class="l">Onsite tickets</div></div>
  </div>
  {svg_line_graph(WEEKLY_TREND)}
  <div class="grid">
    <div class="panel"><h2>Tickets by type</h2>{svg_donut(kc)}</div>
    <div class="panel"><h2>Key figures</h2>{info_table(summary_rows)}</div>
  </div>
  <div class="page2">
    <div class="action-panel"><h2>Tickets by action</h2>{bars(ac.most_common(),accent=BLUE)}</div>
    <div class="narr">
      <div class="ncard"><h3>Monthly Overview</h3><ul>{narr_items("overview")}</ul></div>
      <div class="ncard"><h3>What I learned</h3><ul>{narr_items("learned")}</ul></div>
    </div>
    <div class="narr">
      <div class="ncard"><h3>Plan for next month</h3><ul>{narr_items("next_month")}</ul></div>
    </div>
  </div>
  <div class="foot">Generated {datetime.now().strftime("%d %b %Y")} · ITM Helpdesk monthly report</div>
</div></body></html>'''

def render_pdf(html_path, pdf_path):
    subprocess.run([CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}", html_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def main():
    cfg = dict(CONFIG)
    recs = load_all(cfg["ticket_files"])
    html_str = build_html(recs, cfg)
    hp = os.path.join(cfg["outdir"], "monthly_report_July2026.html")
    pp = os.path.join(cfg["outdir"], "monthly_report_July2026.pdf")
    with open(hp, "w", encoding="utf-8") as f:
        f.write(html_str)
    render_pdf(hp, pp)
    print(f"HTML: {hp}")
    print(f"PDF:  {pp}")
    print(f"Tickets: {len(recs)}")
    print(f"Hands-on hours: {sum(x['hours'] for x in WEEKLY_TREND):.1f}")

if __name__ == "__main__":
    main()
