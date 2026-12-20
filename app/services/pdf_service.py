"""HTML -> PDF conversion with Playwright Chromium or local Chrome/Edge fallback."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

WINDOWS_CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


class PdfError(RuntimeError):
    pass


def find_browser() -> str | None:
    override = os.getenv("CHROME_PATH")
    if override and Path(override).exists():
        return override
    for name in ("chromium", "chromium-browser", "google-chrome", "chrome", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    for p in WINDOWS_CHROME:
        if Path(p).exists():
            return p
    return None


def _count_pages(pdf_path: Path) -> int | None:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf_path)).pages)
    except Exception:
        return None


def _render_chrome(html_path: Path, pdf_path: Path) -> bool:
    exe = find_browser()
    if not exe:
        return False
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_pdf = pdf_path.with_suffix(".tmp.pdf")
    try:
        subprocess.run(
            [
                exe,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--print-to-pdf={tmp_pdf.resolve()}",
                html_path.resolve().as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
    except Exception:
        # Retry with legacy --headless flag for older browsers
        subprocess.run(
            [
                exe,
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={tmp_pdf.resolve()}",
                str(html_path.resolve()),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
    if tmp_pdf.exists() and tmp_pdf.stat().st_size > 0:
        os.replace(tmp_pdf, pdf_path)
        return True
    return False


def _render_playwright(html_path: Path, pdf_path: Path) -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page()
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.pdf(
                path=str(pdf_path.resolve()),
                format="A4",
                print_background=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            )
            browser.close()
        return pdf_path.exists() and pdf_path.stat().st_size > 0
    except Exception:
        return False


def html_to_pdf(html_path: str | Path, pdf_path: str | Path) -> tuple[Path, int | None]:
    html_path, pdf_path = Path(html_path), Path(pdf_path)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    # Prefer local Chrome/Edge on Windows (instant, no missing Chromium binary error)
    if _render_chrome(html_path, pdf_path):
        return pdf_path, _count_pages(pdf_path)
    if _render_playwright(html_path, pdf_path):
        return pdf_path, _count_pages(pdf_path)
    raise PdfError(
        "Không tìm thấy trình duyệt xuất PDF. Cài Chrome/Edge hoặc chạy "
        "`python -m playwright install chromium`, hoặc đặt biến môi trường CHROME_PATH."
    )


def html_str_to_pdf(html_content: str, pdf_path: str | Path) -> tuple[Path, int | None]:
    pdf_path = Path(pdf_path)
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_content)
        tmp_html = Path(tf.name)
    try:
        return html_to_pdf(tmp_html, pdf_path)
    finally:
        tmp_html.unlink(missing_ok=True)
