# Playwright image already carries Chromium and all system libraries needed for PDF export.
FROM mcr.microsoft.com/playwright/python:v1.49.1-noble

ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    HOST=0.0.0.0 \
    PORT=3636 \
    DATA_DIR=/data

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY run.py ./run.py

RUN mkdir -p /data/ticketlist /data/weekly /data/monthly /data/quarterly/exports

EXPOSE 3636
CMD ["python", "run.py"]
