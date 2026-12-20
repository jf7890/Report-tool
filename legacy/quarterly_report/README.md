# Q3 2026 Performance Report Editor

Local English-language editor for the July–September 2026 performance report. The existing weekly/monthly report application is unchanged. No data is sent to an AI service and no email is sent.

## Open / start

Open **http://127.0.0.1:32352** on this PC while the server is running. Port 8081 was rejected by Windows (WinError 10013), so the default is 32352.

To restart, run in PowerShell:

```powershell
& 'C:\Users\ADMIN\AppData\Local\Python\pythoncore-3.14-64\python.exe' -I -X utf8 'D:\ITM\report_tool\performance_report_quarter\run.py' --port 32352
```

Keep that terminal open; Ctrl+C stops the server. The server binds only to 127.0.0.1, not the LAN or internet. If another process uses this port, choose a free port with `--port`; do not stop an unknown process.

## Workflow

1. **Overview & Support:** edit identity, period and summary. Imported totals are read-only.
2. **Infrastructure Projects:** expand each project and confirm outcome, dates, role and team size. Fill contribution, result, challenges, lessons and feedback. No outcome is inferred from a Closed ticket.
3. **Reflection & Q4:** leave blank until ready or add self-assessment and plans.
4. **Save draft** (or Ctrl+S). Data is saved on disk, not only in the browser. Preview/export first saves unsaved edits.
5. **Preview & Export:** open preview, download PDF/HTML or JSON backup. Regenerate the email from saved report fields, then review/edit, save and copy/download its text. Regeneration explicitly asks before replacing manual email edits.

The PDF has three sections: overview, projects and reflection. Short drafts fit three A4 pages; longer text flows onto more pages. Unfinished assessment fields remain visibly unfinished. A save conflict preserves the other tab's saved state; copy unsaved text before reloading.

## Local files

- `third_quarter_2026.xlsx`: original workbook; never overwritten.
- `data/q3-2026.json`: current draft and imported source snapshot.
- `data/q3-2026.backup.json`: previous successful saved state.
- `exports/quarterly_report_Q3_2026.pdf` and `.html`: latest successful exports.
- `exports/quarterly_email_Q3_2026.txt`: editable email export.
- `exports/quarterly_report_Q3_2026.json`: downloaded report snapshot.

Corrupt drafts are not reset automatically. Restore a backup only after preserving the current file and checking which version you want. A changed workbook triggers a warning instead of replacing the saved source facts or narrative.

## Data rules

215 main tickets include the 9 project tickets; do not add them again. The 206 non-project tickets include Support, Onsite and Update operations. The whitespace ID in the Ampfield day-2 record is reconciled to 81786 only when its exact shared fields uniquely match the Project sheet; evidence is retained in Import details.

Project list: HQTS, Chantelle, April new office, Ampfield, CFF, April AP installation. The two April projects remain separate. One project ticket means one day, except 82070 means one hour, as specified by the user. Total: **8 days + 1 hour**. No assumed day-to-hour conversion, team-size multiplication or manual inflation of logged hours. Imported project dates are Planned dates until the user confirms actual dates.

## Tests

`tests/test_browser.py` runs a disposable server/data root and installed Chrome through Playwright, verifies import rules, browser edits/save/reload, email/PDF exports, conflict handling and source preservation. It reads the live app at port 32352 for screenshots but does not change that draft.

```powershell
& 'C:\Users\ADMIN\AppData\Local\Python\pythoncore-3.14-64\python.exe' -I -X utf8 'D:\ITM\report_tool\performance_report_quarter\tests\test_browser.py'
```

Runtime: FastAPI, Uvicorn, Jinja2, openpyxl, pypdf and installed Chrome/Edge. Playwright is only a testing dependency; no separate Chromium download is required.
