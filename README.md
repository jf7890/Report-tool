# ITM Unified Report Studio

A unified web application combining **Weekly**, **Monthly**, and **Quarterly** IT Helpdesk reporting tools into a single platform.

## Key Features

- **Weekly Activity Report** (`/weekly/new`)
  - Enter raw summary figures directly (total tickets, hands-on hours, Support/Onsite/Update, busiest customer, Actions) **or** manage individual ticket rows.
  - Import `weekly-ticketlist` Excel exports (`.xlsx`) to auto-populate tickets, metrics, and reporting period from the `Created` column.
  - Live A4 PDF preview from unsaved form data, then export HTML + PDF using the approved layout.
- **Monthly Activity Report** (`/monthly/new`)
  - Merge multiple weekly Excel exports (`.xlsx`), automatically deduplicating by ticket `ID` and filtering by the `Created` month.
  - Or manually edit the Weekly Trend rows, Kind counts, and Actions breakdown.
  - Live A4 PDF preview and export matching the approved template.
- **Quarterly Performance & Development Report** (`/quarterly/new`, saved Q3 2026 at `/quarterly/q3-2026/edit`)
  - Import a 1–2 sheet quarterly workbook (such as `third_quarter_2026.xlsx`: `TicketExport` + `Project`), merge multiple `weekly-ticketlist` files, **or** enter all metrics manually.
  - Manage monthly breakdowns, ISO weekly counts, infrastructure projects, reflection tables, and auto-generated email drafts.
  - Live A4 PDF preview and export to PDF / HTML / JSON / TXT.
- **Settings** (`/settings`)
  - Configure default technician name, role, and Excel column header mappings.
- **AI Narrative Draft** *(optional)*
  - Set `ANTHROPIC_API_KEY` in `.env` to enable rewriting free-form notes into polished English report bullets.

## Project Structure

```text
Project-web-report/
├── run.py                  # Unified launcher (binds 0.0.0.0:3636 by default)
├── deploy.sh               # Ubuntu deployment script (Python/.venv/deps/Chromium)
├── start.ps1               # Windows launcher
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template
├── .gitattributes          # Enforces LF line endings for Ubuntu/Linux
├── app/
│   ├── main.py             # FastAPI entry point
│   ├── config.py           # Paths, .env loader, persisted config
│   ├── routers/            # dashboard, weekly, monthly, quarterly, api
│   ├── services/           # excel, metrics, narrative, pdf, storage, ai
│   ├── renderers/          # theme + weekly / monthly / quarterly PDF renderers
│   ├── templates/          # Web UI & quarterly PDF templates
│   └── static/             # CSS/JS assets & print stylesheets
├── data/                   # Ticket Excel files & saved weekly/monthly/quarterly reports
└── legacy/                 # Archived standalone scripts for reference
```

## Deployment & Running

### Ubuntu Server (recommended)

```bash
chmod +x deploy.sh

# Check Python >= 3.10, create .venv, install missing packages, check Chromium, and run in foreground
./deploy.sh

# Run in background (nohup, logs written to .run/app.log)
./deploy.sh --bg

# Management commands
./deploy.sh --check       # Check environment and dependencies only
./deploy.sh --status      # Check background process status & /health
./deploy.sh --stop        # Stop background process
./deploy.sh --systemd     # Generate a systemd service unit file
```

### Configuring IP & Port (`.env`)

By default, the server binds to **`0.0.0.0:3636`**.

> Note: **`.venv`** stores only Python and installed libraries — it should not be used to store port settings. Configure `HOST` and `PORT` in **`.env`** (`deploy.sh` creates `.env` from `.env.example` automatically if missing):

```env
HOST=0.0.0.0
PORT=3636
DATA_DIR=./data
```

You can also override via environment variables or CLI flags:
```bash
PORT=4000 ./deploy.sh
python run.py --host 0.0.0.0 --port 4000
```

### Windows

```powershell
python run.py
# or
.\start.ps1
```

Open `http://<server-ip>:3636` (or `http://127.0.0.1:3636` locally).

> PDF export automatically uses system Chrome / Chromium / Edge when available, or Playwright Chromium installed by `deploy.sh`.
