"""ITM palette and shared chart primitives for Weekly & Monthly PDF reports."""
import html
import math

NAVY = "#16335B"
BLUE = "#2E5C9A"
SKY = "#5B8FCB"
MIST = "#AFC4E0"
GOLD = "#E8A317"
ONSITE_RED = "#BA0000"
UPDATE_GOLD = "#FFD700"
INK = "#1A1A1A"
MUTED = "#6B7686"
GRID = "#E7EDF5"
SURFACE = "#FFFFFF"

KIND_COLORS = {"support": NAVY, "onsite": ONSITE_RED, "update": UPDATE_GOLD}
FALLBACK = [NAVY, BLUE, SKY, MIST, GOLD]


def svg_donut(kind_counts) -> str:
    # Accept Counter or dict
    items = [(k, int(v)) for k, v in (kind_counts.most_common() if hasattr(kind_counts, "most_common") else sorted(kind_counts.items(), key=lambda x: -int(x[1]))) if int(v) > 0]
    if not items:
        return (
            '<div class="donut-wrap"><svg viewBox="0 0 200 200" class="donut">'
            '<circle cx="100" cy="100" r="80" fill="none" stroke="#EDF1F7" stroke-width="30"/>'
            '<text x="100" y="96" class="dnum">0</text>'
            '<text x="100" y="118" class="dlbl">TICKETS</text></svg>'
            '<div class="legend"><div class="muted">No data</div></div></div>'
        )
    total = sum(v for _, v in items) or 1
    r, sw, cx, cy = 80, 30, 100, 100
    circ = 2 * math.pi * r

    segs, off = [], 0.0
    for i, (k, s) in enumerate(items):
        dash = s / total * circ
        color = KIND_COLORS.get(k.lower(), FALLBACK[i % len(FALLBACK)])
        segs.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
            f'stroke-width="{sw}" stroke-dasharray="{dash:.2f} {circ - dash:.2f}" '
            f'stroke-dashoffset="{-off:.2f}" transform="rotate(-90 {cx} {cy})"/>'
        )
        off += dash

    # count and percentage stay visually separate — "11 | 46%", never "11 · 46%"
    legend = "".join(
        f'<div class="lg"><span class="dot" style="background:'
        f'{KIND_COLORS.get(k.lower(), FALLBACK[i % len(FALLBACK)])}"></span>'
        f'<b>{html.escape(k)}</b><span class="lgv"><span class="cnt">{s}</span>'
        f'<span class="sep"></span><span class="pct">{s / total * 100:.0f}%</span></span></div>'
        for i, (k, s) in enumerate(items)
    )
    return (
        f'<div class="donut-wrap"><svg viewBox="0 0 200 200" class="donut">{"".join(segs)}'
        f'<text x="100" y="96" class="dnum">{total}</text>'
        f'<text x="100" y="118" class="dlbl">TICKETS</text></svg>'
        f'<div class="legend">{legend}</div></div>'
    )


def bars(pairs, unit="", accent=BLUE) -> str:
    pairs = [(lab, v) for lab, v in pairs if v]
    if not pairs:
        return '<div class="muted">No data</div>'
    mx = max(v for _, v in pairs) or 1
    out = []
    for i, (lab, v) in enumerate(pairs):
        col = NAVY if i == 0 else accent
        val = f"{v:.1f}{unit}" if isinstance(v, float) else f"{v}{unit}"
        out.append(
            f'<div class="bar-row"><span class="bar-lab">{html.escape(str(lab))}</span>'
            f'<span class="bar-track"><span class="bar-fill" '
            f'style="width:{v / mx * 100:.1f}%;background:{col}"></span></span>'
            f'<span class="bar-val">{val}</span></div>'
        )
    return "".join(out)


def info_table(rows) -> str:
    body = "".join(
        f'<tr><td class="k">{html.escape(str(k))}</td>'
        f'<td class="v">{html.escape(str(v))}</td></tr>' for k, v in rows
    )
    return f'<table class="info">{body}</table>'


def narrative_items(items) -> str:
    if not items:
        return '<li class="ph">[ to fill in ]</li>'
    out = []
    for it in items:
        if isinstance(it, (list, tuple)) and len(it) == 2 and it[0]:
            out.append(f'<li><b>{html.escape(str(it[0]))}</b> {html.escape(str(it[1]))}</li>')
        else:
            text = it[1] if isinstance(it, (list, tuple)) else it
            out.append(f'<li>{html.escape(str(text))}</li>')
    return "".join(out)


def svg_line_graph(weeks) -> str:
    if not weeks:
        return ""
    w, h = 760, 260
    ml, mr, mt, mb = 54, 28, 24, 52
    pw, ph = w - ml - mr, h - mt - mb
    max_v = max(max(float(x.get("tickets", 0)), float(x.get("hours", 0))) for x in weeks) or 1
    max_v = math.ceil(max_v / 10) * 10 or 10
    step = max_v / 4

    def x(i):
        return ml + (pw * i / (len(weeks) - 1 if len(weeks) > 1 else 1))

    def y(v):
        return mt + ph - (float(v) / max_v * ph)

    def path_for(key):
        pts = [(x(i), y(row.get(key, 0))) for i, row in enumerate(weeks)]
        return "M " + " L ".join(f"{px:.1f} {py:.1f}" for px, py in pts)

    grid, labels = [], []
    for i in range(5):
        val = step * i
        yy = y(val)
        grid.append(
            f'<line x1="{ml}" y1="{yy:.1f}" x2="{w - mr}" y2="{yy:.1f}" '
            f'stroke="{GRID}" stroke-width="1"/>'
        )
        labels.append(
            f'<text x="{ml - 12}" y="{yy + 4:.1f}" text-anchor="end" '
            f'class="axis-label">{val:.0f}</text>'
        )

    xlabels, dots = [], []
    for i, row in enumerate(weeks):
        xx = x(i)
        tv, hv = float(row.get("tickets", 0)), float(row.get("hours", 0))
        yt, yh = y(tv), y(hv)
        t_lab, h_lab = yt - 10, yh + 18
        if 0 < yt - yh < 40:
            t_lab, h_lab = yt + 20, yh - 10
        xlabels.append(
            f'<text x="{xx:.1f}" y="{h - 27}" text-anchor="middle" '
            f'class="axis-label">{html.escape(str(row.get("week", "")))}</text>'
        )
        xlabels.append(
            f'<text x="{xx:.1f}" y="{h - 12}" text-anchor="middle" '
            f'class="axis-label small">{html.escape(str(row.get("range", "")))}</text>'
        )
        dots.append(
            f'<circle cx="{xx:.1f}" cy="{yt:.1f}" r="5" fill="{GOLD}" '
            f'stroke="{SURFACE}" stroke-width="2"/><text x="{xx:.1f}" '
            f'y="{t_lab:.1f}" text-anchor="middle" '
            f'class="point-label">{int(tv)}</text>'
        )
        dots.append(
            f'<circle cx="{xx:.1f}" cy="{yh:.1f}" r="5" fill="{BLUE}" '
            f'stroke="{SURFACE}" stroke-width="2"/><text x="{xx:.1f}" '
            f'y="{h_lab:.1f}" text-anchor="middle" '
            f'class="point-label">{hv:.1f}h</text>'
        )

    return f'''
    <div class="chart-card">
      <div class="chart-head">
        <h2>Weekly Trend</h2>
        <div class="chart-legend"><span><i style="background:{GOLD}"></i>Tickets</span><span><i style="background:{BLUE}"></i>Hands-on hours</span></div>
      </div>
      <svg class="line-chart" viewBox="0 0 {w} {h}" role="img" aria-label="Monthly weekly trend chart">
        <rect x="0" y="0" width="{w}" height="{h}" fill="white"/>
        {''.join(grid)}
        <line x1="{ml}" y1="{mt}" x2="{ml}" y2="{h - mb}" stroke="#CAD6E6" stroke-width="1"/>
        <line x1="{ml}" y1="{h - mb}" x2="{w - mr}" y2="{h - mb}" stroke="#CAD6E6" stroke-width="1"/>
        {''.join(labels)}
        {''.join(xlabels)}
        <path d="{path_for('tickets')}" fill="none" stroke="{GOLD}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="{path_for('hours')}" fill="none" stroke="{BLUE}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
        {''.join(dots)}
      </svg>
    </div>'''
