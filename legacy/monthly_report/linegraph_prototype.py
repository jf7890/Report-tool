import sys, io, os, math, subprocess, html
from datetime import datetime

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

# =====================================================================
# Line Graph Prototype for Monthly Report — June 2026
# =====================================================================

# Weekly data for June 2026 (from ticket Excel files)
# Week labels and data points
WEEKS = [
    {"label": "W1\n1–5 Jun",   "tickets": 13, "hours": 14.5},
    {"label": "W2\n8–12 Jun",  "tickets": 11, "hours": 25.9},
    {"label": "W3\n15–19 Jun", "tickets": 20, "hours": 37.1},
    {"label": "W4\n22–30 Jun", "tickets": 18, "hours": 42.3},
]

# Palette (matching weekly report)
NAVY = "#16335B"
BLUE = "#2E5C9A"
SKY  = "#5B8FCB"
GOLD = "#E8A317"

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def build_line_graph_svg(weeks):
    """Build a dual-axis SVG line graph: tickets (gold) + hours (blue)."""
    n = len(weeks)

    # Chart dimensions
    W, H = 600, 280
    pad_l, pad_r, pad_t, pad_b = 55, 55, 30, 55
    cw = W - pad_l - pad_r  # chart width
    ch = H - pad_t - pad_b  # chart height

    tickets = [w["tickets"] for w in weeks]
    hours   = [w["hours"]   for w in weeks]

    # Y-axis ranges (add padding)
    max_t = max(tickets)
    max_h = max(hours)
    # Round up to nice numbers
    y_max_t = math.ceil(max_t / 5) * 5  # e.g. 20 -> 20, 21 -> 25
    y_max_h = math.ceil(max_h / 10) * 10  # e.g. 37 -> 40

    # X positions (evenly spaced)
    x_positions = [pad_l + i * (cw / (n - 1)) for i in range(n)] if n > 1 else [pad_l + cw / 2]

    # Y scale functions
    def y_tickets(v):
        return pad_t + ch - (v / y_max_t * ch)

    def y_hours(v):
        return pad_t + ch - (v / y_max_h * ch)

    # Build SVG
    parts = []
    parts.append(f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" '
                 f'style="width:100%;max-width:600px;font-family:Calibri,sans-serif;">')

    # Background
    parts.append(f'<rect width="{W}" height="{H}" fill="#FAFBFD" rx="8"/>')

    # Grid lines (horizontal, based on left Y axis - tickets)
    grid_steps = 5
    for i in range(grid_steps + 1):
        y = pad_t + ch - (i / grid_steps * ch)
        opacity = "0.3" if i > 0 else "0.6"
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{W - pad_r}" y2="{y:.1f}" '
                     f'stroke="#D0D5DD" stroke-width="0.8" opacity="{opacity}"/>')

    # Left Y-axis labels (Tickets — gold)
    for i in range(grid_steps + 1):
        val = int(y_max_t / grid_steps * i)
        y = pad_t + ch - (i / grid_steps * ch)
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" '
                     f'font-size="10" fill="{GOLD}" font-weight="600">{val}</text>')
    parts.append(f'<text x="12" y="{pad_t + ch/2}" text-anchor="middle" '
                 f'font-size="10" fill="{GOLD}" font-weight="700" '
                 f'transform="rotate(-90 12 {pad_t + ch/2})">Tickets</text>')

    # Right Y-axis labels (Hours — blue)
    for i in range(grid_steps + 1):
        val = int(y_max_h / grid_steps * i)
        y = pad_t + ch - (i / grid_steps * ch)
        parts.append(f'<text x="{W - pad_r + 8}" y="{y + 4:.1f}" text-anchor="start" '
                     f'font-size="10" fill="{BLUE}" font-weight="600">{val}h</text>')
    parts.append(f'<text x="{W - 12}" y="{pad_t + ch/2}" text-anchor="middle" '
                 f'font-size="10" fill="{BLUE}" font-weight="700" '
                 f'transform="rotate(90 {W - 12} {pad_t + ch/2})">Hours</text>')

    # X-axis labels
    for i, w in enumerate(weeks):
        x = x_positions[i]
        lines = w["label"].split("\n")
        parts.append(f'<text x="{x:.1f}" y="{H - pad_b + 16}" text-anchor="middle" '
                     f'font-size="10" fill="#4A5568" font-weight="700">{html.escape(lines[0])}</text>')
        if len(lines) > 1:
            parts.append(f'<text x="{x:.1f}" y="{H - pad_b + 28}" text-anchor="middle" '
                         f'font-size="8.5" fill="#8A93A0">{html.escape(lines[1])}</text>')

    # --- LINE 1: Tickets (Gold) ---
    points_t = [(x_positions[i], y_tickets(tickets[i])) for i in range(n)]
    polyline_t = " ".join(f"{x:.1f},{y:.1f}" for x, y in points_t)

    # Area fill under tickets line
    area_t = f"M {points_t[0][0]:.1f},{pad_t + ch} " + " ".join(f"L {x:.1f},{y:.1f}" for x, y in points_t) + f" L {points_t[-1][0]:.1f},{pad_t + ch} Z"
    parts.append(f'<path d="{area_t}" fill="{GOLD}" opacity="0.08"/>')

    # Line
    parts.append(f'<polyline points="{polyline_t}" fill="none" stroke="{GOLD}" '
                 f'stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')

    # Dots + value labels
    for i, (x, y) in enumerate(points_t):
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#fff" stroke="{GOLD}" stroke-width="2.5"/>')
        parts.append(f'<text x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle" '
                     f'font-size="10" fill="{GOLD}" font-weight="800">{tickets[i]}</text>')

    # --- LINE 2: Hours (Blue) ---
    points_h = [(x_positions[i], y_hours(hours[i])) for i in range(n)]
    polyline_h = " ".join(f"{x:.1f},{y:.1f}" for x, y in points_h)

    # Area fill under hours line
    area_h = f"M {points_h[0][0]:.1f},{pad_t + ch} " + " ".join(f"L {x:.1f},{y:.1f}" for x, y in points_h) + f" L {points_h[-1][0]:.1f},{pad_t + ch} Z"
    parts.append(f'<path d="{area_h}" fill="{BLUE}" opacity="0.06"/>')

    # Line
    parts.append(f'<polyline points="{polyline_h}" fill="none" stroke="{BLUE}" '
                 f'stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')

    # Dots + value labels
    for i, (x, y) in enumerate(points_h):
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#fff" stroke="{BLUE}" stroke-width="2.5"/>')
        # Offset label to avoid collision with ticket labels
        label_y = y + 16 if y < points_t[i][1] else y - 10
        parts.append(f'<text x="{x:.1f}" y="{label_y:.1f}" text-anchor="middle" '
                     f'font-size="10" fill="{BLUE}" font-weight="800">{hours[i]:.1f}h</text>')

    parts.append('</svg>')
    return "\n".join(parts)


def build_html(weeks):
    svg = build_line_graph_svg(weeks)

    return f'''<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; margin:0; padding:0; }}
body {{ font-family: Calibri, "Segoe UI", Arial, sans-serif; color:#1A1A1A;
       -webkit-print-color-adjust:exact; print-color-adjust:exact;
       display:flex; justify-content:center; padding:20mm; background:#fff; }}
.container {{ width: 180mm; }}
h1 {{ font-size:18pt; color:{NAVY}; margin-bottom:4mm; font-weight:800; }}
.subtitle {{ font-size:11pt; color:#6B7686; margin-bottom:8mm; }}
.chart-panel {{ background:#fff; border:1px solid #E2E8F2; border-radius:10px;
               padding:8mm; box-shadow:0 2px 6px rgba(22,51,91,.06); }}
.chart-title {{ font-size:13pt; color:{NAVY}; font-weight:800; margin-bottom:5mm; }}
.legend-bar {{ display:flex; gap:6mm; margin-bottom:4mm; font-size:10pt; }}
.legend-item {{ display:flex; align-items:center; gap:2mm; }}
.legend-dot {{ width:10px; height:3px; border-radius:2px; }}
</style></head><body>
<div class="container">
  <h1>Monthly Activity Report — June 2026</h1>
  <div class="subtitle">Nguyễn Văn Nhân · IT Helpdesk Intern · 1 – 30 June 2026</div>

  <div class="chart-panel">
    <div class="chart-title">Weekly Trend — Tickets &amp; Hands-on Time</div>
    <div class="legend-bar">
      <div class="legend-item"><div class="legend-dot" style="background:{GOLD};"></div> <span style="color:{GOLD};font-weight:700;">Tickets</span></div>
      <div class="legend-item"><div class="legend-dot" style="background:{BLUE};"></div> <span style="color:{BLUE};font-weight:700;">Hands-on (hours)</span></div>
    </div>
    {svg}
  </div>
</div>
</body></html>'''


def render_pdf(html_path, pdf_path):
    subprocess.run([CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}", html_path], check=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    outdir = r"D:\ITM\weekly_report\monthly_report"

    html_str = build_html(WEEKS)

    hp = os.path.join(outdir, "linegraph_prototype.html")
    pp = os.path.join(outdir, "linegraph_prototype.pdf")

    with open(hp, "w", encoding="utf-8") as f:
        f.write(html_str)
    render_pdf(hp, pp)

    print(f"HTML: {hp}")
    print(f"PDF:  {pp}")


if __name__ == "__main__":
    main()
