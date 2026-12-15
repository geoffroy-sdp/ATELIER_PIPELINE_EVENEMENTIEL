# --- Stage builder : venv + dépendances ---
FROM python:3.12.16-trixie AS builder
WORKDIR /app
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- Stage final : uniquement le venv et worker.py ---
FROM python:3.12.16-slim-trixie
WORKDIR /app
RUN useradd --no-create-home --shell /usr/sbin/nologin --uid 10001 worker
COPY --from=builder /opt/venv /opt/venv
COPY worker.py .
ENV PATH="/opt/venv/bin:$PATH"
USER 10001

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9100/metrics', timeout=2)"]

CMD ["python", "worker.py"]