"""September 2026 monthly report — offline driver reusing the report_tool app package.

Same pipeline as build_monthly_august.py: load the five weekly exports, split
tickets into weeks by Created date (in-month only), hand-set trend labels to
match the weekly report names, render, export PDF + sidecar.
"""
import sys, io, shutil
from datetime import datetime, timedelta
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, r"D:\ITM\report_tool")

from app import excel, render_monthly, settings, store
from app.pdf import html_to_pdf

YEAR, MONTH = 2026, 9
SOURCES = [
    r"D:\ITM\weekly_report\weekly-ticketlist\ticket2026-31_Aug-4-Sep.xlsx",
    r"D:\ITM\weekly_report\weekly-ticketlist\ticket2020_7-11_Sep.xlsx",
    r"D:\ITM\weekly_report\weekly-ticketlist\ticket2026_14-18Sep.xlsx",
    r"D:\ITM\weekly_report\weekly-ticketlist\ticket21-25_Sep.xlsx",
    r"D:\ITM\weekly_report\weekly-ticketlist\ticket2026_28Sep-1Oct.xlsx",
]

# Monday starts of each September week (last bucket capped at Oct 1).
WEEKS = [(8, 31), (9, 7), (9, 14), (9, 21), (9, 28)]
# Labels shown on the trend x-axis; default Mon+4d, override where the weekly
# report's own period name differs.
LABELS = {4: "28 Sep–1 Oct"}

NARRATIVE = {
    "overview": [
        ("Busy field month: ", "September closed with 74 tickets, including heavy onsite work — WiFi access point deployments at Classic Fine Foods and April Vietnam, camera installations at Ampfield and Chantelle, the AGS September maintenance and several UPS and network visits."),
        ("Short first week: ", "The month opened with the National Day holiday, so the first week only ran from 1 September — support and paperwork were rearranged around the break."),
        ("Steady support mix: ", "Day-to-day support kept running throughout the month — Outlook and MFA issues, license renewals, printers, SharePoint and file recovery."),
    ],
    "learned": [
        ("AP deployment at scale: ", "Installing 8 Meraki access points at CFF and 3 more at April Vietnam, following the earlier warehouse survey, gave me repeated practice with the full wireless deployment flow — positioning, mounting, cabling and bringing each AP online."),
        ("Mounting the right way: ", "The CFF rework taught me the most practical lesson of the month — assess the mounting surface first and fix to a solid point such as the steel frame between ceiling tiles, instead of defaulting to the ceiling."),
        ("Hardware installation routine: ", "Camera installations at Ampfield and Chantelle made the physical routine — choosing positions, running cables, configuring devices — feel much more familiar."),
    ],
    "next_month": [
        ("Apply the mounting lesson: ", "At every new site, choose the installation position logically and confirm the fixing method with the customer's IT before finishing the job."),
        ("Survey reporting skills: ", "Continue practising professional survey reports, including a BOM (Bill of Materials) table for the proposed equipment."),
    ],
}

def main():
    settings.ensure_dirs()
    names = []
    for src in SOURCES:
        tgt = settings.TICKET_DIR / src.split("\\")[-1]
        shutil.copyfile(src, tgt)
        names.append(tgt.name)

    cfg = settings.load_config()
    recs, seen = [], set()
    for name in names:
        for r in excel.load_tickets(settings.TICKET_DIR / name, cfg["columns"]):
            if str(r["id"]) in seen:
                continue
            seen.add(str(r["id"]))
            recs.append(r)
    in_month = [r for r in recs
                if r["created"] and r["created"].year == YEAR and r["created"].month == MONTH]
    print("in-month tickets:", len(in_month))

    trend = []
    for i, (m, d) in enumerate(WEEKS):
        start = datetime(YEAR, m, d)
        end = (datetime(YEAR, WEEKS[i + 1][0], WEEKS[i + 1][1]) if i < len(WEEKS) - 1
               else datetime(YEAR, MONTH + 1, 1))
        mine = [r for r in in_month if start <= r["created"] < end]
        trend.append({
            "week": f"W{i + 1}",
            "range": LABELS.get(i, excel.trend_label(start, start + timedelta(days=4))),
            "tickets": len(mine),
            "hours": round(sum(r["realtime"] for r in mine if r["realtime"]), 1),
            "source": names[0] if False else "",  # per-source not needed; set below
        })
        trend[-1]["source"] = names[i]
    for t in trend:
        print(f"{t['week']} {t['range']}: {t['tickets']} tickets, {t['hours']} h")

    meta = {
        "year": YEAR, "month": MONTH,
        "period": "September 2026",
        "technician": cfg["technician"],
        "role": cfg["role"],
        "sources": names,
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
