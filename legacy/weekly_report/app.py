import streamlit as st
import io, os, math, subprocess, html, tempfile
from collections import Counter, defaultdict
from datetime import datetime
import openpyxl

st.set_page_config(page_title="ITM Report Generator", page_icon="📊", layout="wide")

# =====================================================================
# CORE LOGIC (From previous CLI script)
# =====================================================================
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NAVY="#16335B"; BLUE="#2E5C9A"; SKY="#5B8FCB"; MIST="#AFC4E0"; GOLD="#E8A317"
DONUT_COLORS = [NAVY, "#E63946", "#F4A261", "#2A9D8F", "#E9C46A"]

def load_data(uploaded_file):
    wb = openpyxl.load_workbook(uploaded_file, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []

    idx = {h: i for i, h in enumerate(rows[0])}

    def g(r, k): return r[idx[k]] if k in idx else None
    def fnum(v):
        try: return float(v)
        except (TypeError, ValueError): return None
    def fdate(v):
        if isinstance(v, datetime): return v
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try: return datetime.strptime(str(v).strip(), fmt)
            except (TypeError, ValueError): continue
        return None

    recs = []
    for r in rows[1:]:
        if g(r, "ID") in (None, ""): continue
        recs.append({
            "id": g(r, "ID"),
            "customer": (g(r, "Customer") or "").strip(),
            "kind": (g(r, "Kind") or "").strip(),
            "action": (g(r, "Action") or "").strip(),
            "subject": (g(r, "Subject") or "").strip(),
            "realtime": fnum(g(r, "Realtime (Hour)")),
            "created": fdate(g(r, "Created"))
        })
    return recs

def svg_donut(kc):
    if not kc: return '<div class="muted">No data</div>'
    order = [k for k, _ in kc.most_common()]
    sizes = [kc[k] for k in order]
    total = sum(sizes) or 1
    ring = DONUT_COLORS
    R, sw, cx, cy = 80, 30, 100, 100
    circ = 2 * math.pi * R
    segs = []
    off = 0
    for i, (k, s) in enumerate(zip(order, sizes)):
        frac = s / total
        dash = frac * circ
        segs.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" '
            f'stroke="{ring[i%len(ring)]}" stroke-width="{sw}" '
            f'stroke-dasharray="{dash:.2f} {circ-dash:.2f}" '
            f'stroke-dashoffset="{-off:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        off += dash
    legend = "".join(
        f'<div class="lg"><span class="dot" style="background:{ring[i%len(ring)]}"></span>'
        f'<b>{html.escape(k)}</b><span class="lgv">{s} · {s/total*100:.0f}%</span></div>'
        for i, (k, s) in enumerate(zip(order, sizes))
    )
    return (f'<div class="donut-wrap"><svg viewBox="0 0 200 200" class="donut">{"".join(segs)}'
        f'<text x="100" y="96" class="dnum">{total}</text>'
        f'<text x="100" y="118" class="dlbl">TICKETS</text></svg>'
        f'<div class="legend">{legend}</div></div>')

def bars(pairs, unit="", accent=BLUE):
    if not pairs: return '<div class="muted">No data</div>'
    mx = max(v for _, v in pairs) or 1
    out = []
    for i, (lab, v) in enumerate(pairs):
        w = v / mx * 100
        col = NAVY if i == 0 else accent
        val = f"{v:.1f}{unit}" if isinstance(v, float) else f"{v}{unit}"
        out.append(f'<div class="bar-row"><span class="bar-lab">{html.escape(str(lab))}</span>'
            f'<span class="bar-track"><span class="bar-fill" style="width:{w:.1f}%;background:{col}"></span></span>'
            f'<span class="bar-val">{val}</span></div>')
    return "".join(out)

def info_table(rows):
    out = "".join(f'<tr><td class="k">{html.escape(str(k))}</td><td class="v">{html.escape(str(v))}</td></tr>' for k, v in rows)
    return f'<table class="info">{out}</table>'

def narr_items(text):
    if not text.strip(): return '<li class="ph">[ to fill in ]</li>'
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    out = []
    for line in lines:
        # Simple parsing: if contains ':', bold the first part
        if ':' in line:
            parts = line.split(':', 1)
            out.append(f'<li><b>{html.escape(parts[0])}:</b> {html.escape(parts[1])}</li>')
        else:
            out.append(f'<li>{html.escape(line)}</li>')
    return "".join(out)

def build_html(recs, cfg, narrative_text):
    N = len(recs)
    prev_N = cfg.get("prev_tickets", 0)
    diff_N = N - prev_N
    diff_sign = "+" if diff_N > 0 else ""
    vs_last_week = f" ({diff_sign}{diff_N} vs last week)" if (prev_N > 0 and diff_N != 0) else ""

    kc = Counter(r["kind"] for r in recs if r["kind"])
    ac = Counter(r["action"] for r in recs if r["action"])

    rts = [r["realtime"] for r in recs if r["realtime"]]
    sr = sum(rts)
    avg = sr / len(rts) if rts else 0

    onsite = [r for r in recs if r["kind"].lower() == "onsite"]
    onh = sum(r["realtime"] for r in onsite if r["realtime"])

    support = [r for r in recs if r["kind"].lower() == "support"]
    sup_rt = [r["realtime"] for r in support if r["realtime"]]
    sup_avg = sum(sup_rt) / len(sup_rt) if sup_rt else 0

    summary_rows = [
        ("Total tickets handled", f"{N}{vs_last_week}"),
        ("Hands-on time logged", f"{sr:.1f} hours"),
        ("Average per ticket", f"{avg*60:.0f} min ({avg:.2f} h)"),
        ("Avg. resolution (Support)", f"{sup_avg*60:.0f} min over {len(support)} tickets"),
        ("Onsite work", f"{onh:.1f} h across {len(onsite)} tickets"),
    ]

    history = ""
    if N <= cfg.get("ticket_history_max", 0):
        rows = ""
        for r in sorted(recs, key=lambda x: (x["created"] or datetime.min)):
            dt = r["created"].strftime("%d %b") if r["created"] else ""
            rt = f"{r['realtime']:.1f}" if r["realtime"] else "—"
            subj = r["subject"] if len(r["subject"]) <= 60 else r["subject"][:58] + "…"
            rows += (f'<tr><td>{r["id"]}</td><td>{html.escape(r["customer"])}</td>'
                f'<td><span class="tag k-{r["kind"].lower()}">{html.escape(r["kind"])}</span></td>'
                f'<td>{html.escape(r["action"])}</td><td class="subj">{html.escape(subj)}</td>'
                f'<td>{dt}</td><td class="num">{rt}</td></tr>')
        if rows:
            history = f'''<section class="block">
              <h2>Ticket history</h2>
              <table class="tickets"><thead><tr>
                <th>ID</th><th>Customer</th><th>Type</th><th>Action</th><th>Subject</th><th>Date</th><th>Hrs</th>
              </tr></thead><tbody>{rows}</tbody></table></section>'''

    html_content = f'''<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; margin:0; padding:0; }}
body {{ font-family: Calibri, "Segoe UI", Arial, sans-serif; color:#1A1A1A; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
.page {{ width:210mm; min-height:297mm; padding:0 0 14mm; }}
.hero {{ background:linear-gradient(120deg,{NAVY} 0%,{BLUE} 70%,{SKY} 100%); color:#fff; padding:13mm 14mm 11mm; position:relative; }}
.hero .ey {{ font-size:11pt; letter-spacing:3px; color:{GOLD}; font-weight:700; }}
.hero h1 {{ font-size:30pt; font-weight:800; margin:3px 0 6px; letter-spacing:.3px; }}
.hero .meta {{ font-size:11.5pt; opacity:.92; }}
.hero .meta b {{ font-weight:700; }}
.cards {{ display:flex; gap:7mm; padding:9mm 14mm 4mm; }}
.card {{ flex:1; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:7mm 5mm; text-align:center; box-shadow:0 2px 6px rgba(22,51,91,.06); }}
.card .v {{ font-size:27pt; font-weight:800; color:{NAVY}; line-height:1; }}
.card .l {{ font-size:9.5pt; color:#6B7686; margin-top:5px; font-weight:600; text-transform:uppercase; letter-spacing:.5px; }}
.grid {{ display:flex; gap:7mm; padding:4mm 14mm; }}
.panel {{ flex:1; background:#fff; border:1px solid #E2E8F2; border-radius:10px; padding:6mm; }}
.panel h2, .block h2 {{ font-size:13.5pt; color:{NAVY}; font-weight:800; margin-bottom:5mm; }}
.donut-wrap {{ display:flex; align-items:center; gap:4mm; }}
.donut {{ width:38mm; height:38mm; flex-shrink:0; }}
.dnum {{ font-size:34px; font-weight:800; fill:{NAVY}; text-anchor:middle; }}
.dlbl {{ font-size:11px; fill:#8A93A0; text-anchor:middle; font-weight:700; letter-spacing:1px; }}
.legend {{ flex:1; min-width:0; }}
.lg {{ display:flex; align-items:center; margin:3mm 0; font-size:11pt; white-space:nowrap; }}
.dot {{ width:11px; height:11px; border-radius:3px; margin-right:7px; flex-shrink:0; }}
.lg b {{ color:{NAVY}; font-weight:700; }}
.lgv {{ margin-left:auto; padding-left:5mm; color:#6B7686; white-space:nowrap; }}
.info {{ width:100%; border-collapse:collapse; font-size:10.5pt; }}
.info tr {{ border-bottom:1px solid #EDF1F7; }}
.info tr:last-child {{ border-bottom:none; }}
.info td {{ padding:2.6mm 1mm; vertical-align:top; }}
.info td.k {{ color:{NAVY}; font-weight:700; width:52%; }}
.info td.v {{ color:#1A1A1A; text-align:right; font-weight:600; }}
.bar-row {{ display:flex; align-items:center; margin:3mm 0; font-size:10.5pt; }}
.bar-lab {{ width:34mm; color:#1A1A1A; }}
.bar-track {{ flex:1; height:9px; background:#EDF1F7; border-radius:5px; overflow:hidden; }}
.bar-fill {{ display:block; height:100%; border-radius:5px; }}
.bar-val {{ width:13mm; text-align:right; font-weight:700; color:{NAVY}; }}
.narr {{ display:flex; gap:7mm; padding:4mm 14mm; }}
.ncard {{ flex:1; background:#F7F9FC; border-left:4px solid {GOLD}; border-radius:8px; padding:5mm 6mm; }}
.ncard h3 {{ font-size:11.5pt; color:{NAVY}; font-weight:800; margin-bottom:3mm; }}
.ncard ul {{ list-style:none; }}
.ncard li {{ font-size:10.5pt; line-height:1.5; margin:2mm 0; padding-left:5mm; position:relative; }}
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
.k-support {{ background:{BLUE}; }} .k-onsite {{ background:{NAVY}; }} .k-update {{ background:{SKY}; }}
.muted {{ color:#A8B0BD; font-style:italic; }}
.foot {{ text-align:center; font-size:8.5pt; color:#A8B0BD; padding:6mm 14mm 0; }}
/* Force page break before narrative section so it doesn't split */
.narr-container {{ page-break-before: always; padding-top: 10mm; }}
</style></head><body><div class="page">
  <div class="hero">
    <div class="ey">ITM MANAGEMENT · IT HELPDESK</div>
    <h1>Weekly Activity Report</h1>
    <div class="meta"><b>{html.escape(cfg["technician"])}</b> · {html.escape(cfg["role"])} &nbsp;|&nbsp; {html.escape(cfg["period"])} &nbsp;|&nbsp; All tickets</div>
  </div>
  <div class="cards">
    <div class="card">
        <div class="v">{N}</div>
        <div class="l">Tickets handled<br><span style="text-transform:none; font-weight:normal; font-size:8.5pt;">({diff_sign}{diff_N} vs last week)</span></div>
    </div>
    <div class="card"><div class="v">{sr:.1f}<span style="font-size:15pt">h</span></div><div class="l">Hands-on time</div></div>
    <div class="card"><div class="v">{avg*60:.0f}<span style="font-size:15pt">m</span></div><div class="l">Avg / ticket</div></div>
    <div class="card"><div class="v">{onh:.1f}<span style="font-size:15pt">h</span></div><div class="l">Onsite ({len(onsite)})</div></div>
  </div>
  <div class="grid">
    <div class="panel"><h2>Tickets by type</h2>{svg_donut(kc)}</div>
    <div class="panel"><h2>Key figures</h2>{info_table(summary_rows)}
    </div>
  </div>
  <div class="grid"><div class="panel"><h2>Tickets by action</h2>{bars(ac.most_common(),accent=BLUE)}</div></div>

  <div class="narr-container">
    <div class="narr">
      <div class="ncard" style="flex: 1.5;"><h3>Important Tickets & Difficulties</h3><ul>{narr_items(narrative_text["difficulties"])}</ul></div>
      <div class="ncard" style="flex: 1;"><h3>What I learned</h3><ul>{narr_items(narrative_text["learned"])}</ul></div>
    </div>
    <div class="narr">
      <div class="ncard" style="flex: 1.5;"><h3>Plan for next week</h3><ul>{narr_items(narrative_text["next_week"])}</ul></div>
      <div class="ncard" style="flex: 1;"><h3>Short-term goals</h3><ul>{narr_items(narrative_text["goals"])}</ul></div>
    </div>
  </div>
  {history}
  <div class="foot">Generated {datetime.now().strftime("%d %b %Y")} · ITM Helpdesk weekly report</div>
</div></body></html>'''
    return html_content

def render_pdf(html_path, pdf_path):
    # Ensure Chrome exists
    if not os.path.exists(CHROME):
        raise FileNotFoundError(f"Chrome executable not found at {CHROME}. Check the path.")

    result = subprocess.run([CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}", html_path], capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f"Chrome PDF generation failed: {result.stderr}")

# =====================================================================
# STREAMLIT UI
# =====================================================================

st.title("ITM Report Generator 🚀")
st.markdown("Automated generation of Weekly & Monthly activity reports and standard prompts.")

tab1, tab2, tab3 = st.tabs(["Weekly Report", "Monthly Report", "Saved Prompts"])

# --- TAB 1: WEEKLY REPORT ---
with tab1:
    st.header("Weekly Report")
    st.markdown("Upload the ticket export file, fill in your narrative, and click generate.")

    col_input1, col_input2 = st.columns(2)
    with col_input1:
        uploaded_file = st.file_uploader("Upload Ticket History (Excel .xlsx)", type=["xlsx"])
    with col_input2:
        prev_tickets = st.number_input("Number of tickets LAST week", min_value=0, value=0, help="Used for the (+X vs last week) calculation")
        period = st.text_input("Period (e.g. 22 – 26 June 2026)", value="22 – 26 June 2026")

    st.subheader("Technician Details")
    col_tech1, col_tech2 = st.columns(2)
    with col_tech1:
        technician = st.text_input("Technician Name", value="Nguyễn Văn Nhân")
    with col_tech2:
        role = st.text_input("Role", value="IT Helpdesk Intern")

    st.subheader("Narrative Sections")
    st.info("Write one item per line. Use `Bold Header: details here` syntax to emphasize the start of an item.")

    narrative_text = {}
    col_narr1, col_narr2 = st.columns(2)
    with col_narr1:
        narrative_text["difficulties"] = st.text_area("Important Tickets & Difficulties", height=150,
            value="Artelia Tickets: Handled tickets for Artelia on their separate web system. Straightforward with no technical difficulties.\nReporting & Compliance: Evaluated as solid on technical side, but reporting skills (emails, tickets) noted as weak.")
        narrative_text["next_week"] = st.text_area("Plan for next week", height=150,
            value="Focus on Reporting: Study and apply standard templates.\nProactive Ticket Creation: Create tickets *before* starting sessions.")
    with col_narr2:
        narrative_text["learned"] = st.text_area("What I learned", height=150,
            value="Technical vs. Procedural: Technical ability is only half the job. Process is equally important.\nTicket creation timing: Jumping into remote support without creating a ticket first is incorrect.")
        narrative_text["goals"] = st.text_area("Short-term goals", height=150,
            value="Fully meet the IT Lead's requirements for professional ticket writing.\nStrictly adhere to the rule of creating tickets prior to commencing work.")

    ticket_history_max = st.number_input("Max tickets to show history table", min_value=0, value=0, help="Set to 0 to completely hide the ticket history table at the end.")

    if st.button("🚀 Generate Report", type="primary"):
        if uploaded_file is None:
            st.error("Please upload an Excel file first.")
        else:
            with st.spinner("Processing data & generating PDF..."):
                try:
                    # Configuration dictionary
                    cfg = {
                        "technician": technician,
                        "role": role,
                        "period": period,
                        "prev_tickets": prev_tickets,
                        "ticket_history_max": ticket_history_max
                    }

                    # Process Excel Data
                    recs = load_data(uploaded_file)

                    if not recs:
                        st.warning("No valid tickets found in the uploaded file. Check the format.")
                    else:
                        # Build HTML
                        html_str = build_html(recs, cfg, narrative_text)

                        # Use temp files for the conversion process
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".html") as html_file:
                            html_file.write(html_str.encode('utf-8'))
                            html_path = html_file.name

                        pdf_path = html_path.replace(".html", ".pdf")

                        # Convert to PDF
                        render_pdf(html_path, pdf_path)

                        # Read the generated PDF for downloading
                        with open(pdf_path, "rb") as f:
                            pdf_data = f.read()

                        st.success("✅ Report generated successfully!")

                        col_dl1, col_dl2 = st.columns(2)
                        with col_dl1:
                            # Generate a clean filename based on period
                            clean_period = "".join([c if c.isalnum() else "" for c in period.split(" ")[0]])
                            filename = f"weekly_report_{clean_period}.pdf"
                            st.download_button("📥 Download PDF Report", data=pdf_data, file_name=filename, mime="application/pdf")
                        with col_dl2:
                            st.download_button("📥 Download HTML Source", data=html_str, file_name=filename.replace(".pdf", ".html"), mime="text/html")

                        # Cleanup temp files
                        try:
                            os.remove(html_path)
                            os.remove(pdf_path)
                        except:
                            pass

                except Exception as e:
                    st.error(f"Error generating report: {str(e)}")


# --- TAB 2: MONTHLY REPORT ---
with tab2:
    st.header("Monthly Report")
    st.info("🚧 Module under development. Will be updated based on future requirements.")
    st.markdown("""
    **Planned features:**
    - Aggregate multiple weekly datasets
    - Month-over-month trend analysis
    - General Maintenance Computer tracking dashboard
    """)

# --- TAB 3: SAVED PROMPTS ---
with tab3:
    st.header("Saved Templates & Prompts")
    st.markdown("Quick access to standardized company templates.")

    template_selection = st.selectbox("Select Template",
        ["Weekly Report Submission Email", "Onsite Service Email", "Research Ticket (Reason/Res)", "Operational Ticket (Reason/Res)"])

    if template_selection == "Weekly Report Submission Email":
        st.code("""Dear Mr. Nhàn,

Please find attached my weekly activity report for the period <Start Date> – <End Date>.

Summary:

| Metric | Value |
| :--- | :--- |
| **Total tickets handled** | [N] |
| **Hands-on time logged** | [sr] hours |
| **Average time per ticket** | [avg] hours |
| **Avg. resolution time (Support only)** | [sup_avg] minutes |
| **Onsite work** | [onh] hours across [ons_len] tickets |

The full report includes the visual breakdown, difficulties encountered, lessons learned, notable cases, and my short-term goals for the next 2–3 weeks.

I look forward to your feedback.

Best regards,
Nhan NV""", language="markdown")
        st.caption("Paste the markdown table directly into Outlook or Teams.")

    elif template_selection == "Onsite Service Email":
        st.code("""**Subject:** RE: [Ticket ID : <ticket-id>] <ticket title>

Dear Mr. <ClientContact>,

I would like to send you report task Onsite to <Task description>

**Main task:**
- #<ticket-id> <ticket title> -> **Done**
    ⇨ Reason: <one-line reason>
    ⇨ Action: <2-3 sentence resolution, third person, past tense>

**Working hours:**

| Tasks | Working Time | Total Time | Tech |
| :--- | :--- | :--- | :--- |
| Ticket <ticket-id> | <Start> – <End> | <Total> hours | <Tech Names> |

**Please review a report detail below:**
**SCOPE OF WORK**

| Action to do | Detail information | Status | Remark |
| :--- | :--- | :--- | :--- |
| <Action> | <Bullet points of details> | Done | <Remark text> |

*Note:*
*This photo was taken after the work was completed.*
[Attach image link/reference here]""", language="markdown")

    elif template_selection == "Research Ticket (Reason/Res)":
        st.code("""**Reason:**
This research is to provide a deeper understanding of [topic/subject areas], with a focus on [broad goal/user impact].

**Resolution:**
The report covers both theoretical and practical aspects: [comma-separated list of sections in the report] — improving daily support efficiency and problem-solving skills.""", language="markdown")

    elif template_selection == "Operational Ticket (Reason/Res)":
        st.code("""**Reason:**
[One short sentence stating the request or routine activity, e.g., "User reported that an Excel file could not be printed."]

**Resolution:**
The technician [what was done]. [Findings/evidence like event log IDs or tools used]. [Current state of the machine / confirmation from user].

# Example for software installation:
The technician installed [Software] as requested by the user. The application was successfully activated and is functioning properly.

# Example for troubleshooting:
The technician checked the system logs and found Event ID [XX]. Proceeded to clear the temp files and rebuild the user profile. Currently, the device is working normally and the user confirmed the issue is resolved.""", language="markdown")
