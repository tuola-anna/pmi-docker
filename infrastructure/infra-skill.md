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
Инфраструктура должна лежать в папке `infrastructure/` в корне репозитория.
**Важное правило для сборки (Build Context):**
При деплое на хостинг (SnapDeploy) контекст сборки — это корень репозитория.

- **Запрещено:** Использовать ../ в COPY внутри Dockerfile или в context в docker-compose.yml для продакшена.
- **Правильно:** Dockerfile должен лежать рядом с кодом (внутри src/backend/), либо пути должны быть относительными от корня.

## 2. Docker Compose (Оркестрация)
Файл: `infrastructure/docker-compose.yml`

### Сервис `backend`
*   **Build Context:** ../src/backend (для локальной разработки). В облаке — ./src/backend.
*   **Dockerfile:** `Dockerfile` (лежит в src/backend/)
*   **Port Mapping:** `8000:8000` (Kjrfkmyj)
*   **Volumes:** `../data/models:/app/data/models:ro` (ReadOnly)
*   **Env File:** `../.env`

### Сервис `frontend`
*   **Build Context:** `../frontend`
*   **Dockerfile:** `Dockerfile.frontend` (в infrastructure/).
*   **Port Mapping:** `3000:80`
*   **Depends On:** `backend` (обязательно для порядка запуска)

### Network
Использовать сеть по умолчанию (bridge), чтобы сервисы видели друг друга по именам (`backend`, `frontend`).

## 3. Backend Containerization (infrastructure/Dockerfile)
1.  **Base Image:** `python:3.11-slim`.
2.  **Workdir:** `/app`.
3.  **Dependencies:** Копировать `../src/backend/requirements.txt`.
4.  **Model:** Модель **не** копируется в образ (она придет через Volume), но путь `/app/data/models` должен существовать.
5.  **CMD:** `CMD "sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"`

## 4. Frontend Containerization (infrastructure/Dockerfile.frontend)
Использовать **Multi-stage build**:
1.  **Stage 1 (Builder):** `node:lts-alpine`. Установить зависимости, собрать статику (если используется Vite/webpack).
2.  **Stage 2 (Runtime):** `nginx:alpine`.
3.  **Копирование:** Скопировать собранные файлы (или просто `index.html`, `css/`, `js/`) в `/usr/share/nginx/html`.
4. **Nginx Config:** Скопировать ../infrastructure/nginx.conf в /etc/nginx/conf.d/default.conf.

## 5. Nginx Configuration (infrastructure/nginx.conf)
Файл должен лежать в `infrastructure/nginx.conf` 

### Логика проксирования:
*   **Статика:** Запросы к `/` обслуживаются из `/usr/share/nginx/html`.
*   **API Proxy:** Все запросы, начинающиеся с `/predict`, пробрасываются на `http://backend:8000`.

### Пример конфига:
```nginx
server {
    listen 80;

    location / {
        root /usr/share/nginx/html;
        index index.html;
        try_files $uri $uri/ /index.html;
    }

    location /predict/ {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```
## 6. Environment and Secrets Management (Управление секретами и окружением):Environment Variables (Переменные)
*   **Backend:** Использует .env файл. Ключевая переменная MODEL_PATH=/app/data/models/model.pkl.
*   **Frontend:** Запрещено хардкодить URL бэкенда. В script.js используется относительный путь: fetch('/predict', ...). 

## 7. SnapDeploy / Cloud Deployment (Деплой на хостинг)

### 7.1. Healthcheck (Критично для старта)
SnapDeploy убивает контейнер, если он не ответил "OK" в течение 30–60 секунд. 
*   **Backend:** В `main.py` (FastAPI) обязан быть эндпоинт `/health`, возвращающий `{"status": "ok"}` со статусом 200.
*   **Docker Compose:** ВВ сервисе backend (с отступом!) должен быть блок:
```yaml
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 40s # Даем время на загрузку модели в память
```

### 7.2. Переменная PORT (Динамический порт)
На SnapDeploy порт **не фиксирован**. Платформа сама назначает свободный порт и передает его в переменной окружения `$PORT`.
*   **Запрет:** Жесткое --port 8000 в CMD
*   **Реализация:** См. п.3 (Backend CMD). Использовать `${PORT:-8000}`.
*   **Frontend:** Ngnix слушает 80 порт *внутри*. Проброс 3000:80 - только в локальном `docker-compose.yml`.

### 7.3. Сборка (Build vs Runtime)
- **Запрет:** Команды `COPY ../src/backend .` в Dockerfile.
- **Правило:** Пути в COPY — только относительные от расположения самого Dockerfile.
- **Структура:** Лучшее решение — Dockerfile лежит внутри `src/backend/`. В `docker-compose.yml` для облака context: `./src/backend`.

### 7.4. "Засыпание" (Sleep / Hibernation)
Бесплатные тарифы "засыпают" через 15 минут без запросов.
*   **Требование к агенту:** При первом запросе (когда контейнер просыпается) модель может грузиться 20–40 секунд.
*   **Настройка:** В `start_period` у healthcheck (см. п. 8.1) должно стоять **минимум 40 секунд**, иначе платформа "убьет" контейнер раньше, чем CatBoost загрузит веса в память.

## 8. Definition of Done (Обновлено для Cloud)
*   [ ] В `main.py` есть `@app.get("/health")`.
*   [ ] В `docker-compose.yml` у backend есть `healthcheck` со `start_period: 40s`.
*   [ ] В `CMD` бэкенда порт берется из переменной `$PORT` (или стоит дефолт 8000 через `${PORT:-8000}`).
*   [ ] В репозитории нет `COPY ../` в Dockerfile (пути относительные от самого Dockerfile).
*   [ ] `docker compose up --build` работает локально.
*   [ ] `curl http://localhost:8000/health` возвращает `ok`.