FROM python:3.11-slim

WORKDIR /app

# Зависимости (build context = корень репо)
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Создаём директорию для модели (модель монтируется через Volume)
RUN mkdir -p /app/data/models

# Код приложения (build context = корень репо)
COPY backend/api/ ./api/

# Пользователь (не root)
RUN useradd --create-home appuser
USER appuser

# Порт и запуск
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

# Healthcheck
HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=40s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1
