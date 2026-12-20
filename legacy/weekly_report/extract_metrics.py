import sys, io, openpyxl
from datetime import datetime
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

def calc(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    headers = rows[0]
    idx = {h:i for i,h in enumerate(headers)}
    total = 0; rt_sum = 0
    onsite_hrs = 0; onsite_cnt = 0
    support_hrs = 0; support_cnt = 0
    for r in rows[1:]:
        if r[idx["ID"]] in (None, ""): continue
        total += 1
        rt = r[idx["Realtime (Hour)"]]
        kind = (r[idx["Kind"]] or "").strip()
        try:
            v = float(rt); rt_sum += v
            if kind == "Onsite": onsite_hrs += v; onsite_cnt += 1
            elif kind == "Support": support_hrs += v; support_cnt += 1
        except (TypeError, ValueError): pass
    avg = rt_sum / total if total else 0
    sup_avg = (support_hrs / support_cnt * 60) if support_cnt else 0
    return total, rt_sum, avg, sup_avg, onsite_hrs, onsite_cnt

# WEEKLY
t,h,a,sa,oh,oc = calc("D:/ITM/weekly_report/ticket2020_8.xlsx")
print("=== WEEKLY (25 May - 5 June) ===")
print(f"Total tickets: {t}")
print(f"Hands-on time: {h:.1f} hours")
print(f"Avg time/ticket: {a:.2f} hours")
print(f"Avg resolution (Support): {sa:.0f} minutes")
print(f"Onsite: {oh:.1f} hours across {oc} tickets")
print()

# MONTHLY - all June 2026 tickets
def calc_monthly(files):
    total = 0; rt_sum = 0
    onsite_hrs = 0; onsite_cnt = 0
    support_hrs = 0; support_cnt = 0
    for f in files:
        wb = openpyxl.load_workbook(f"D:/ITM/weekly_report/{f}", data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        headers = rows[0]
        idx = {h:i for i,h in enumerate(headers)}
        for r in rows[1:]:
            if r[idx["ID"]] in (None, ""): continue
            created = r[idx["Created"]]
            if isinstance(created, datetime):
                dt = created
            else:
                try: dt = datetime.strptime(str(created).strip()[:19], "%Y-%m-%d %H:%M:%S")
                except: continue
            if dt.month != 6 or dt.year != 2026: continue
            total += 1
            rt = r[idx["Realtime (Hour)"]]
            kind = (r[idx["Kind"]] or "").strip()
            try:
                v = float(rt); rt_sum += v
                if kind == "Onsite": onsite_hrs += v; onsite_cnt += 1
                elif kind == "Support": support_hrs += v; support_cnt += 1
            except (TypeError, ValueError): pass
    avg = rt_sum / total if total else 0
    sup_avg = (support_hrs / support_cnt * 60) if support_cnt else 0
    return total, rt_sum, avg, sup_avg, onsite_hrs, onsite_cnt

mt,mh,ma,msa,moh,moc = calc_monthly(["ticket2020_8.xlsx","ticket2020_12.xlsx","ticket2020_22.xlsx","ticket2020_29.xlsx","ticket2020_3.xlsx"])
print("=== MONTHLY (June 2026) ===")
print(f"Total tickets: {mt}")
print(f"Hands-on time: {mh:.1f} hours")
print(f"Avg time/ticket: {ma:.2f} hours")
print(f"Avg resolution (Support): {msa:.0f} minutes")
print(f"Onsite: {moh:.1f} hours across {moc} tickets")
