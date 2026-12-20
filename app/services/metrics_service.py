"""Shared metric and chart computation for weekly, monthly, and quarterly reports."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from math import ceil, cos, pi, sin


def weekly_metrics(recs: list[dict], hours_override: float | None = None) -> dict:
    n = len(recs)
    kinds = Counter(r["kind"] for r in recs if r.get("kind"))
    actions = Counter(r["action"] for r in recs if r.get("action"))

    logged = [r["realtime"] for r in recs if r.get("realtime") is not None and r.get("realtime") > 0]
    raw_hours = sum(logged)
    hours = raw_hours if hours_override is None else float(hours_override)

    if hours_override is None:
        avg = (raw_hours / len(logged)) if logged else 0.0
    else:
        avg = (hours / n) if n else 0.0

    onsite = [r for r in recs if (r.get("kind") or "").lower() == "onsite"]
    support = [r for r in recs if (r.get("kind") or "").lower() == "support"]
    update = [r for r in recs if (r.get("kind") or "").lower() == "update"]

    onsite_hours = sum(r["realtime"] for r in onsite if r.get("realtime"))
    support_rt = [r["realtime"] for r in support if r.get("realtime")]
    support_avg = (sum(support_rt) / len(support_rt)) if support_rt else 0.0

    by_customer: dict[str, float] = defaultdict(float)
    for r in recs:
        if r.get("realtime"):
            by_customer[r.get("customer") or "—"] += float(r["realtime"])
    busiest = max(by_customer.items(), key=lambda x: x[1]) if by_customer else ("—", 0.0)

    return {
        "n": n,
        "kinds": kinds,
        "actions": actions,
        "raw_hours": raw_hours,
        "hours": hours,
        "avg": avg,
        "onsite": onsite,
        "support": support,
        "update": update,
        "onsite_hours": onsite_hours,
        "support_avg": support_avg,
        "busiest": busiest,
    }


def in_month(recs: list[dict], year: int, month: int) -> list[dict]:
    return [
        r for r in recs
        if r.get("created") and r["created"].year == year and r["created"].month == month
    ]


def quarterly_chart_data(source: dict) -> dict:
    """Compute pie segments, ISO week line chart points, and monthly rows.

    Works seamlessly for BOTH:
    - Saved `q3-2026.json` snapshots (which have `tickets` + `months` with total/nonproject)
    - Manually edited or newly imported quarterly snapshots (which have explicit `kinds`, `weeks`, `months`)
    """
    # 1. Determine monthly rows
    raw_months = source.get("months") or []
    tickets = source.get("tickets") or []

    # Check if explicit counts are already present on months rows
    has_explicit_months = bool(raw_months) and ("support" in raw_months[0])
    if has_explicit_months:
        months_out = [
            {
                "month": m["month"],
                "counts": [
                    int(m.get("support", 0)),
                    int(m.get("onsite", 0)),
                    int(m.get("update", 0)),
                    int(m.get("project", 0)),
                    int(m.get("total", 0)),
                ],
            }
            for m in raw_months
        ]
    else:
        # Derive from tickets (original Q3 2026 snapshot format)
        m_keys = [m["month"] for m in raw_months] or ["2026-07", "2026-08", "2026-09"]
        monthly_counters = {k: Counter() for k in m_keys}
        for t in tickets:
            created = t.get("created") or ""
            key = created[:7]
            if key in monthly_counters:
                c = monthly_counters[key]
                c["Project" if t.get("is_project") else t.get("kind", "")] += 1
                c["Total"] += 1
        months_out = [
            {
                "month": k,
                "counts": [monthly_counters[k][kind] for kind in ("Support", "Onsite", "Update", "Project", "Total")],
            }
            for k in m_keys
        ]

    # 2. Determine weekly series
    if source.get("weeks"):
        weeks = [
            {
                "week": str(w.get("week", "")),
                "dates": str(w.get("dates", "")),
                "count": int(w.get("count", 0)),
            }
            for w in source["weeks"]
        ]
    else:
        # Compute from tickets inside quarter bounds
        year = int(source.get("year") or 2026)
        q = int(source.get("quarter") or 3)
        sm = (q - 1) * 3 + 1
        em = sm + 2
        start = date(year, sm, 1)
        end = date(year, 12, 31) if em == 12 else date(year, em + 1, 1) - timedelta(days=1)
        counts: Counter = Counter()
        for t in tickets:
            created = t.get("created")
            if not created:
                continue
            cd = date.fromisoformat(created[:10])
            if start <= cd <= end:
                counts[cd - timedelta(days=cd.weekday())] += 1
        weeks = []
        monday = start - timedelta(days=start.weekday())
        while monday <= end:
            first, last = max(monday, start), min(monday + timedelta(days=6), end)
            weeks.append({
                "week": f"W{monday.isocalendar().week}",
                "dates": f"{first:%d %b} – {last:%d %b}",
                "count": int(counts[monday]),
            })
            monday += timedelta(days=7)

    if not weeks:
        weeks = [{"week": "W1", "dates": "—", "count": 0}]

    max_count = max(5, ceil(max(w["count"] for w in weeks) / 5) * 5)
    denom = max(1, len(weeks) - 1)
    for i, w in enumerate(weeks):
        x = 42 + i * 410 / denom
        y = 208 - w["count"] / max_count * 166
        w.update(x=x, y=y)

    # 3. Determine kinds pie chart
    if source.get("kinds"):
        kinds = {
            "Support": int(source["kinds"].get("Support", 0)),
            "Onsite": int(source["kinds"].get("Onsite", 0)),
            "Update": int(source["kinds"].get("Update", 0)),
        }
    else:
        kc: Counter = Counter()
        for t in tickets:
            if t.get("kind"):
                kc[t["kind"]] += 1
        kinds = {
            "Support": int(kc.get("Support", 0)),
            "Onsite": int(kc.get("Onsite", 0)),
            "Update": int(kc.get("Update", 0)),
        }

    total = sum(kinds.values()) or 1
    segments, angle = [], -pi / 2
    for index, name in enumerate(("Support", "Onsite", "Update")):
        count = kinds[name]
        sweep = 2 * pi * count / total
        stop = angle + sweep
        # Handle 100% single slice edge case
        if sweep >= 2 * pi - 1e-6:
            path = "M 120 26 A 84 84 0 1 1 119.999 26 Z"
            mid = -pi / 2
        elif count == 0:
            path = "M 120 110 Z"
            mid = angle
        else:
            x1, y1 = 120 + 84 * cos(angle), 110 + 84 * sin(angle)
            x2, y2 = 120 + 84 * cos(stop), 110 + 84 * sin(stop)
            large = 1 if sweep > pi else 0
            path = f"M 120 110 L {x1:.3f} {y1:.3f} A 84 84 0 {large} 1 {x2:.3f} {y2:.3f} Z"
            mid = (angle + stop) / 2
        segments.append({
            "name": name,
            "count": count,
            "share": f"{count / total:.1%}",
            "slot": index + 1,
            "path": path,
            "label_x": 120 + 110 * cos(mid),
            "label_y": 110 + 99 * sin(mid),
        })
        angle = stop

    step = max(5, ceil(max_count / 5))
    # Prefer clean multiples of 5
    if step % 5 != 0:
        step = ceil(step / 5) * 5
    ticks = [{"count": i, "y": 208 - i / max_count * 166} for i in range(0, max_count + 1, 5)]
    if len(ticks) > 8:
        ticks = [{"count": i, "y": 208 - i / max_count * 166} for i in range(0, max_count + 1, step)]

    return {
        "weeks": weeks,
        "segments": segments,
        "total": sum(kinds.values()),
        "months": months_out,
        "points": " ".join(f'{w["x"]:.3f},{w["y"]:.3f}' for w in weeks),
        "ticks": ticks,
        "kinds": kinds,
    }
