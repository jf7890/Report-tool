"""August 2026 monthly report — offline driver reusing the report_tool app package.

Same pipeline as the web UI's /monthly/save: load tickets, hand-set the weekly
trend (per the tool's editable-trend design), render, export PDF + sidecar.

Trend uses the CURRENT numbers in Ticketlist_Aug-2026.xlsx so the trend totals,
donut and key figures all agree (late-logged hours on 79651/79927/80026 make
these slightly higher than the weeklies sent at the time).
"""
import sys, io, shutil
from datetime import datetime
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, r"D:\ITM\report_tool")

from app import excel, render_monthly, settings, store
from app.pdf import html_to_pdf

YEAR, MONTH = 2026, 8
SRC = r"D:\ITM\weekly_report\weekly-ticketlist\Ticketlist_Aug-2026.xlsx"

# Monday starts of each August week (last bucket capped at the month edge).
WEEKS = [(8, 3), (8, 10), (8, 17), (8, 24)]

NARRATIVE = {
    "overview": [
        ("Steady month: ", "63 tickets handled across support, onsite and update work, with regular onsite days at Artelia and customer visits to Food Source, Woodnet, Hung Phat, The Cocoa Project and La Petite Ecole."),
        ("First site survey: ", "Took part in my first WiFi site survey at the Hung Phat warehouse for a new Access Point installation — measuring the site and drawing a preliminary layout of the warehouse."),
        ("Wide support mix: ", "From printing, licensing and connectivity issues to onsite laptop backups and a UPS re-installation after warranty."),
    ],
    "learned": [
        ("WiFi site survey: ", "Learned the survey process for an Access Point installation — walking the site, taking measurements, recording workspace details — and sketched the warehouse layout by hand."),
        ("Field cabling diagnosis: ", "Traced a warehouse network outage down to a damaged cable core at Food Source and brought the line back temporarily by swapping the wire pair."),
        ("Licensing routine: ", "Renewed AutoCAD/Revit trial licenses several times over the month and can now complete the whole renewal flow without step-by-step guidance."),
    ],
    "next_month": [
        ("Survey reporting skills: ", "Learn how a professional site-survey report is written and practise adding a BOM (Bill of Materials) table for the proposed access points."),
        ("Close out open cases: ", "Follow up the tickets still open after the holiday fortnight and keep the hotline response quick."),
    ],
}

def main():
    settings.ensure_dirs()
    src_name = shutil.copyfile(SRC, settings.TICKET_DIR / SRC.split("\\")[-1]).name

    cfg = settings.load_config()
    recs = excel.load_tickets(settings.TICKET_DIR / src_name, cfg["columns"])
    in_month = [r for r in recs
                if r["created"] and r["created"].year == YEAR and r["created"].month == MONTH]

    trend = []
    for i, (m, d) in enumerate(WEEKS):
        start = datetime(YEAR, m, d)
        end = (datetime(YEAR, m, d + 7) if i < len(WEEKS) - 1
               else datetime(YEAR, MONTH + 1, 1))
        mine = [r for r in in_month if start <= r["created"] < end]
        trend.append({
            "week": f"W{i + 1}",
            "range": excel.trend_label(start, start.replace(day=d + 4)),  # Mon–Fri label
            "tickets": len(mine),
            "hours": round(sum(r["realtime"] for r in mine if r["realtime"]), 1),
            "source": src_name,
        })
    for t in trend:
        print(f"{t['week']} {t['range']}: {t['tickets']} tickets, {t['hours']} h")

    meta = {
        "year": YEAR, "month": MONTH,
        "period": "August 2026",
        "technician": cfg["technician"],
        "role": cfg["role"],
        "sources": [src_name],
        "trend": trend,
        "narrative": NARRATIVE,
        "notes_raw": "",
    }

    stem = store.monthly_stem(meta["period"])
    paths = store.paths("monthly", stem)
    paths["html"].write_text(render_monthly.build_html(in_month, meta), encoding="utf-8")
    html_to_pdf(paths["html"], paths["pdf"])
    store.save_sidecar("monthly", stem, meta)
    print(f"HTML: {paths['html']}")
    print(f"PDF:  {paths['pdf']}")
    print(f"JSON: {paths['json']}")

if __name__ == "__main__":
    main()
