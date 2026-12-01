FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN mkdir -p /app/data/models

COPY data/models/model.pkl /app/data/models/model.pkl
COPY api/ ./api/

ENV MODEL_PATH=/app/data/models/model.pkl

RUN useradd --create-home appuser
USER appuser

CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=40s \
  CMD sh -c "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:${PORT:-8000}/health')\"" || exit 1
