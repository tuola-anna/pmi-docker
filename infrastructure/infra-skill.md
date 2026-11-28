---
name: infrastructure
description: Правила контейнеризации, оркестрации (Docker Compose) и конфигурации Nginx.
---

# Infrastructure Skill

## Goal (Цель)
Обеспечить изолированное развертывание MLOps-сервиса в двух контейнерах:
1.  `pmi-backend`: FastAPI + CatBoost.
2.  `pmi-frontend`: Nginx (статический сайт).
Связь между ними осуществляется через Docker-сеть и обратный прокси Nginx.

## 1. Project Structure (Структура папок)

```
PMI_docker/
├── backend/                    # ← бэкенд (Dockerfile + код)
│   ├── Dockerfile              # ← build context = backend/ (SnapDeploy)
│   ├── requirements.txt        # ← fastapi, uvicorn, catboost...
│   ├── api/                    # ← FastAPI app
│   └── ml/                     # ← обучение модели
├── frontend/                   # ← фронтенд (Dockerfile + статика)
│   ├── Dockerfile              # ← build context = frontend/ (SnapDeploy)
│   ├── index.html
│   ├── css/
│   └── js/
├── infrastructure/
│   ├── docker-compose.yml      # ← для SnapDeploy (облако)
│   ├── docker-compose.local.yml# ← для локальной разработки
│   └── nginx.conf              # ← nginx конфиг (proxy /predict → backend)
├── data/
│   ├── raw/macro.csv
│   └── models/model.pkl
└── .env
```

**Критичное правило:** SnapDeploy использует **директорию с Dockerfile как build context**.
Пути в COPY — только от корня этой директории (`requirements.txt`, `api/`).
**Запрещено** использовать `../` в COPY внутри Dockerfile.
**Важно:** в compose-файлах build context = `backend` / `frontend` (относительно `infrastructure/`).

## 2. Сборка образов

### 2.1. Локальная разработка

```bash
docker compose -f infrastructure/docker-compose.local.yml up --build
```

**Файл:** `infrastructure/docker-compose.local.yml`
- `context: backend` / `context: frontend` (относительно `infrastructure/`)
- `dockerfile: backend/Dockerfile` / `dockerfile: frontend/Dockerfile`
- Маппинг портов: `8000:8000` (backend), `3000:80` (frontend)
- Модель монтируется через Volume: `../data/models:/app/data/models:ro` (от `infrastructure/` к корню репо)

**Запуск:** `docker compose -f infrastructure/docker-compose.local.yml up --build`
**Доступ:** Frontend → `http://localhost:3000`, API → `http://localhost:8000`

### 2.2. Облако (SnapDeploy)

```bash
docker compose -f infrastructure/docker-compose.yml up --build
```

**Файл:** `infrastructure/docker-compose.yml`
- `context: backend` / `context: frontend` (SnapDeploy использует директорию с Dockerfile как build context)
- `dockerfile: Dockerfile`
- SnapDeploy сам клонирует репозиторий и собирает образы из Dockerfile при каждом пуше в привязанную ветку.
- **Важно:** build context = директория с Dockerfile, пути в COPY — относительны этой директории.

## 3. Backend Containerization (`backend/Dockerfile`)

1.  **Base Image:** `python:3.11-slim`.
2.  **Workdir:** `/app`.
3.  **Dependencies:** `COPY requirements.txt .` (build context = `backend/`).
4.  **Code:** `COPY api/ ./api/`.
5.  **Model:** Модель **не** копируется в образ (она монтируется через Volume), но путь `/app/data/models` должен существовать.
6.  **User:** Запуск от `appuser` (не root).
7.  **CMD:** `CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]`
8.  **HEALTHCHECK:** `python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"`

## 4. Frontend Containerization (`frontend/Dockerfile`)

**Single stage (nginx:alpine):**
1.  **Base Image:** `nginx:alpine`.
2.  **Копирование:** `COPY . /usr/share/nginx/html/` (build context = `frontend/`).
3.  **Config:** `COPY nginx.conf /etc/nginx/conf.d/default.conf`.
4.  **Env injection:** `config.js` генерируется на основе `BACKEND_URL` из окружения.

## 5. Nginx Configuration (`frontend/nginx.conf`)

Файл `infrastructure/nginx.conf` удалён — проксирование `/predict` не используется.

### Логика фронтенда:
*   **Статика:** Nginx раздает файлы из `/usr/share/nginx/html`.
*   **API запросы:** JavaScript делает прямые `fetch()` к бэкенду через `window.BACKEND_URL`.
*   **Config injection:** `config.js` генерируется в Dockerfile на основе переменной `BACKEND_URL`.

## 6. Environment and Secrets Management

*   **Backend:** Использует `.env` файл. Ключевая переменная `MODEL_PATH=/app/data/models/model.pkl`.
*   **Frontend:** Запрещено хардкодить URL бэкенда. В `script.js` используется относительный путь: `fetch('/predict', ...)`.

## 7. SnapDeploy / Cloud Deployment

### 7.1. Healthcheck (Критично для старта)
SnapDeploy убивает контейнер, если он не ответил "OK" в течение 30–60 секунд.
*   **Backend:** В `main.py` (FastAPI) обязан быть эндпоинт `/health`, возвращающий `{"status": "ok"}` со статусом 200.
*   **Docker Compose:** В сервисе backend должен быть блок:
```yaml
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 40s
```

### 7.2. Переменная PORT (Динамический порт)
На SnapDeploy порт **не фиксирован**. Платформа сама назначает свободный порт и передаёт его в переменной окружения `$PORT`.
*   **Запрет:** Жёсткое `--port 8000` в CMD.
*   **Реализация:** Использовать `${PORT:-8000}`.

### 7.3. Интеграция с GitHub
SnapDeploy работает через **вебхук GitHub**:
1.  Привязываем репозиторий + ветку (`main`) к контейнеру в панели SnapDeploy.
2.  При каждом пуше в `main` SnapDeploy клонирует репозиторий и собирает образы из Dockerfile.
3.  Разворачивает контейнеры с собранными образами.

**CI/CD в GitHub Actions** (`ci-cd.yml`) содержит только проверку кода (`ruff check`). Сборку и деплой выполняет SnapDeploy самостоятельно.

### 7.4. "Засыпание" (Sleep / Hibernation)
Бесплатные тарифы "засыпают" через 15 минут без запросов.
*   При первом запросе (когда контейнер просыпается) модель может грузиться 20–40 секунд.
*   **Настройка:** `start_period: 40s` в healthcheck.

## 8. Definition of Done

*   [ ] В `main.py` есть `@app.get("/health")`.
*   [ ] В `docker-compose.yml` у backend есть `healthcheck` со `start_period: 40s`.
*   [ ] В `CMD` бэкенда порт берётся из переменной `$PORT` (`${PORT:-8000}`).
*   [ ] В репозитории нет `COPY ../` в Dockerfile (пути относительные от самого Dockerfile).
*   [ ] `docker compose -f infrastructure/docker-compose.local.yml up --build` работает локально.
*   [ ] `curl http://localhost:8000/health` возвращает `ok`.
*   [ ] SnapDeploy привязан к ветке `main` и собирает образы из Dockerfile.
