"""Local-only quarterly report editor; never mounts the source-data directory."""
import json
import os
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from storage import Store, ConflictError, StorageError
from render import report_html, email_draft, ENV
from charts import chart_data
from pdf_export import html_to_pdf

BASE = Path(__file__).resolve().parent
EXPORT_NAMES = {'pdf': 'quarterly_report_Q3_2026.pdf', 'html': 'quarterly_report_Q3_2026.html',
                'email': 'quarterly_email_Q3_2026.txt', 'json': 'quarterly_report_Q3_2026.json'}


class SaveRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_revision: int = Field(ge=1)
    editable: dict


class RevisionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=1)


def create_app(root=None, source_path=None):
    root = Path(root or os.environ.get('QUARTER_DATA_ROOT') or BASE)
    source_path = Path(source_path or BASE / 'third_quarter_2026.xlsx')
    store = Store(root, source_path)
    exports = root / 'exports'
    export_lock = RLock()
    app = FastAPI(title='Q3 Performance Report', docs_url=None, redoc_url=None)
    app.state.store = store
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', 'testserver'])
    app.mount('/static', StaticFiles(directory=BASE / 'static'), name='static')

    @app.middleware('http')
    async def local_requests(request, call_next):
        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            origin = request.headers.get('origin')
            if origin:
                parsed = urlsplit(origin)
                if parsed.scheme != request.url.scheme or parsed.netloc != request.headers.get('host'):
                    return JSONResponse({'detail': 'Cross-origin writes are not allowed.'}, status_code=403)
            if request.headers.get('sec-fetch-site') == 'cross-site':
                return JSONResponse({'detail': 'Cross-site writes are not allowed.'}, status_code=403)
            if request.headers.get('content-type', '').split(';')[0] != 'application/json':
                return JSONResponse({'detail': 'JSON content required.'}, status_code=415)
            if int(request.headers.get('content-length', '0')) > 2_000_000:
                return JSONResponse({'detail': 'Request too large.'}, status_code=413)
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; frame-ancestors 'self'; base-uri 'none'; form-action 'self'"
        return response

    @app.exception_handler(ConflictError)
    async def conflict(request, exc):
        return JSONResponse({'detail': str(exc)}, status_code=409)

    @app.exception_handler(StorageError)
    async def storage_error(request, exc):
        return JSONResponse({'detail': str(exc)}, status_code=500)

    def snapshot(revision):
        state = store.get()
        if state['revision'] != revision:
            raise HTTPException(409, 'The saved report changed. Reload before preview/export.')
        return state

    @app.get('/', response_class=HTMLResponse)
    def editor():
        return ENV.get_template('editor.html').render(chart=chart_data(store.get()['source']))

    @app.get('/api/report')
    def get_report():
        return store.get()

    @app.put('/api/report')
    def save_report(payload: SaveRequest):
        try:
            return store.save(payload.editable, payload.expected_revision)
        except ConflictError:
            raise
        except (ValidationError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get('/preview', response_class=HTMLResponse)
    def preview(revision: int):
        return report_html(snapshot(revision))

    @app.post('/api/email/regenerate')
    def regenerate(payload: RevisionRequest):
        return email_draft(snapshot(payload.revision))

    @app.post('/export/{kind}')
    def export(kind: str, payload: RevisionRequest):
        if kind not in EXPORT_NAMES:
            raise HTTPException(404)
        with export_lock:
            state = snapshot(payload.revision)
            exports.mkdir(parents=True, exist_ok=True)
            destination = exports / EXPORT_NAMES[kind]
            try:
                if kind == 'pdf':
                    pages = html_to_pdf(report_html(state), destination)
                else:
                    if kind == 'html':
                        content = report_html(state)
                    elif kind == 'email':
                        email = state['editable']['email']
                        content = 'Subject: ' + email['subject'] + '\n\n' + email['body']
                    else:
                        content = json.dumps(state, ensure_ascii=False, indent=2)
                    temporary = destination.with_suffix(destination.suffix + '.tmp')
                    temporary.write_text(content, encoding='utf-8')
                    os.replace(temporary, destination)
                    pages = None
            except (RuntimeError, OSError) as exc:
                raise HTTPException(503, str(exc)) from exc
            return {'url': '/download/' + destination.name, 'filename': destination.name, 'pages': pages}

    @app.get('/download/{filename}')
    def download(filename: str):
        if filename not in EXPORT_NAMES.values() or not (exports / filename).is_file():
            raise HTTPException(404)
        return FileResponse(exports / filename, filename=filename)

    @app.get('/health')
    def health():
        return {'status': 'ok', 'app': 'quarterly-performance'}

    return app
