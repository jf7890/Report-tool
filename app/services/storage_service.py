"""Unified file persistence for ticket exports and weekly / monthly / quarterly reports."""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

from .. import config

SAFE = re.compile(r"[^A-Za-z0-9()\-_. ]+")


def safe_stem(text: str) -> str:
    cleaned = SAFE.sub("", (text or "").strip()).strip()
    return cleaned or "report"


def weekly_stem(period_short: str) -> str:
    tag = safe_stem(period_short)
    if tag.startswith("weekly_report("):
        return tag
    return f"weekly_report({tag})"


def monthly_stem(period: str) -> str:
    tag = safe_stem(period).replace(" ", "")
    if tag.startswith("monthly_report("):
        return tag
    return f"monthly_report({tag})"


def quarterly_stem(period_label: str) -> str:
    # e.g. "Q3 2026 | July–September" -> "q3-2026"
    m = re.search(r"Q([1-4])\s*(\d{4})", period_label or "", re.IGNORECASE)
    if m:
        return f"q{m.group(1)}-{m.group(2)}"
    return safe_stem(period_label).lower().replace(" ", "-")


def _dir(kind: str) -> Path:
    if kind == "weekly":
        return config.WEEKLY_DIR
    if kind == "monthly":
        return config.MONTHLY_DIR
    if kind == "quarterly":
        return config.QUARTERLY_DIR
    raise ValueError(f"Unknown report kind: {kind}")


def paths(kind: str, stem: str) -> dict[str, Path]:
    stem = safe_stem(stem)
    if kind == "quarterly":
        base = config.QUARTERLY_DIR / stem
        exp = config.QUARTERLY_EXPORTS_DIR / f"quarterly_report_{stem.upper().replace('-', '_')}"
        return {
            "json": base.with_suffix(".json"),
            "backup": base.with_suffix(".backup.json"),
            "html": exp.with_suffix(".html"),
            "pdf": exp.with_suffix(".pdf"),
            "email": config.QUARTERLY_EXPORTS_DIR / f"quarterly_email_{stem.upper().replace('-', '_')}.txt",
        }
    base = _dir(kind) / stem
    return {
        "html": base.with_suffix(".html"),
        "pdf": base.with_suffix(".pdf"),
        "json": base.with_suffix(".json"),
    }


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", prefix=path.name + ".", suffix=".tmp",
            dir=path.parent, delete=False,
        ) as fh:
            tmp_path = Path(fh.name)
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def save_sidecar(kind: str, stem: str, meta: dict) -> None:
    config.ensure_dirs()
    p = paths(kind, stem)["json"]
    data = dict(meta)
    now = datetime.now().isoformat(timespec="seconds")
    data.setdefault("created_at", now)
    data["updated_at"] = now
    data["kind"] = kind
    data["stem"] = stem
    if kind == "quarterly" and p.exists():
        _atomic_write_text(paths(kind, stem)["backup"], p.read_text(encoding="utf-8"))
    _atomic_write_text(p, json.dumps(data, ensure_ascii=False, indent=2))


def load_sidecar(kind: str, stem: str) -> dict | None:
    p = paths(kind, stem)["json"]
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def list_reports(kind: str) -> list[dict]:
    config.ensure_dirs()
    d = _dir(kind)
    if kind == "quarterly":
        stems = {
            p.stem for p in d.glob("*.json")
            if not p.name.endswith(".backup.json")
        }
    else:
        stems = {p.stem for p in d.glob("*.pdf")} | {p.stem for p in d.glob("*.html")} | {p.stem for p in d.glob("*.json")}

    out = []
    for stem in stems:
        p = paths(kind, stem)
        meta = load_sidecar(kind, stem) or {}
        if kind == "quarterly":
            period = (meta.get("editable") or {}).get("period_label") or meta.get("period") or stem.upper()
            updated_files = [f for f in (p["json"], p["pdf"], p["html"]) if f.exists()]
        else:
            period = meta.get("period", "")
            updated_files = [f for f in p.values() if f.exists()]
        mtime = max((f.stat().st_mtime for f in updated_files), default=0)
        # Also detect legacy exported PDF for Q3 2026
        has_pdf = p["pdf"].exists()
        if kind == "quarterly" and not has_pdf and stem == "q3-2026":
            legacy_pdf = config.QUARTERLY_EXPORTS_DIR / "quarterly_report_Q3_2026.pdf"
            has_pdf = legacy_pdf.exists()
        out.append({
            "stem": stem,
            "kind": kind,
            "period": period,
            "editable": bool(meta),
            "has_pdf": has_pdf,
            "has_html": p["html"].exists(),
            "updated": datetime.fromtimestamp(mtime).strftime("%d %b %Y %H:%M") if mtime else "",
            "mtime": mtime,
        })
    return sorted(out, key=lambda x: x["mtime"], reverse=True)


def delete_report(kind: str, stem: str) -> None:
    for f in paths(kind, stem).values():
        if f.exists():
            f.unlink()


def list_ticket_files() -> list[dict]:
    config.ensure_dirs()
    out = []
    for p in sorted(config.TICKET_DIR.glob("*.xlsx"), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.name.startswith("~$"):
            continue
        out.append({
            "name": p.name,
            "size_kb": round(p.stat().st_size / 1024),
            "updated": datetime.fromtimestamp(p.stat().st_mtime).strftime("%d %b %Y %H:%M"),
        })
    return out


def ticket_path(name: str) -> Path:
    p = (config.TICKET_DIR / Path(name).name).resolve()
    if p.parent != config.TICKET_DIR.resolve():
        raise ValueError("Invalid ticket file path")
    return p
