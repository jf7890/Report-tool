"""Unified ITM Report Tool — FastAPI entry point."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import config
from .routers import api, dashboard, monthly, quarterly, weekly

APP_DIR = Path(__file__).resolve().parent

app = FastAPI(title="ITM Unified Report Studio")
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")

app.include_router(dashboard.router)
app.include_router(weekly.router)
app.include_router(monthly.router)
app.include_router(quarterly.router)
app.include_router(api.router)


@app.on_event("startup")
def _startup():
    config.ensure_dirs()


@app.get("/health")
def health():
    return {"status": "ok", "app": "itm-unified-report-studio"}
