"""Installed Chrome/Edge export, isolated profiles and bounded execution."""
import os
from pathlib import Path
import subprocess
import tempfile
from pypdf import PdfReader

BROWSERS = [r'C:\Program Files\Google\Chrome\Application\chrome.exe',
            r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
            r'C:\Program Files\Microsoft\Edge\Application\msedge.exe']


def html_to_pdf(html, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    for exe in [os.environ.get('CHROME_PATH', '')] + BROWSERS:
        if not exe or not Path(exe).is_file():
            continue
        with tempfile.TemporaryDirectory(prefix='quarter-pdf-') as temp:
            folder = Path(temp)
            source, pdf = folder / 'report.html', folder / 'report.pdf'
            source.write_text(html, encoding='utf-8')
            try:
                result = subprocess.run([exe, '--headless', '--disable-gpu', '--no-pdf-header-footer',
                    '--no-first-run', '--disable-extensions', f'--user-data-dir={folder / "profile"}',
                    f'--print-to-pdf={pdf}', source.as_uri()], capture_output=True, timeout=90)
                if result.returncode or not pdf.is_file():
                    raise RuntimeError('Browser did not produce a PDF.')
                reader = PdfReader(pdf)
                if not reader.pages:
                    raise RuntimeError('Empty PDF.')
                # Atomic replacement only after complete rendering/validation.
                temporary = destination.with_suffix('.pdf.tmp')
                temporary.write_bytes(pdf.read_bytes())
                os.replace(temporary, destination)
                return len(reader.pages)
            except (subprocess.TimeoutExpired, OSError, RuntimeError, ValueError) as exc:
                errors.append(f'{Path(exe).name}: {exc}')
    raise RuntimeError('PDF export failed. Draft is safe. ' + '; '.join(errors or ['Chrome/Edge not found.']))
