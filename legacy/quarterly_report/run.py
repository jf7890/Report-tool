"""Run from any working directory: python -I run.py [--port 32352]."""
import argparse
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
# Only the trusted app directory is added; the workbook is never executed.
sys.path.insert(0, str(BASE))
import uvicorn
from main import create_app

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=32352)
    parser.add_argument('--data-root', type=Path, default=BASE)
    args = parser.parse_args()
    app = create_app(args.data_root)
    # Validate and initialize source/draft before advertising a usable service.
    app.state.store.get()
    uvicorn.run(app, host='127.0.0.1', port=args.port, access_log=True)
