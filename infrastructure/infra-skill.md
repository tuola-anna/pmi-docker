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


## 2. Docker Compose (Оркестрация)
Файл: `infrastructure/docker-compose.yml`

### Сервис `backend`
*   **Build Context:** `../src/backend`
*   **Dockerfile:** `../infrastructure/Dockerfile`
*   **Port Mapping:** `8000:8000`
*   **Volumes:** `../data/models:/app/data/models:ro` (ReadOnly)
*   **Env File:** `../.env`

### Сервис `frontend`
*   **Build Context:** `../frontend`
*   **Dockerfile:** `../infrastructure/Dockerfile.frontend`
*   **Port Mapping:** `3000:80`
*   **Depends On:** `backend` (обязательно для порядка запуска)

### Network
Использовать сеть по умолчанию (bridge), чтобы сервисы видели друг друга по именам (`backend`, `frontend`).

## 3. Backend Containerization (infrastructure/Dockerfile)
1.  **Base Image:** `python:3.11-slim`.
2.  **Workdir:** `/app`.
3.  **Dependencies:** Копировать `../src/backend/requirements.txt`.
4.  **Model:** Модель **не** копируется в образ (она придет через Volume), но путь `/app/data/models` должен существовать.
5.  **CMD:** `uvicorn api.main:app --host 0.0.0.0 --port 8000`.

## 4. Frontend Containerization (infrastructure/Dockerfile.frontend)
Использовать **Multi-stage build**:
1.  **Stage 1 (Builder):** `node:lts-alpine`. Установить зависимости, собрать статику (если используется Vite/webpack).
2.  **Stage 2 (Runtime):** `nginx:alpine`.
3.  **Копирование:** Скопировать собранные файлы (или просто `index.html`, `css/`, `js/`) в `/usr/share/nginx/html`.

## 5. Nginx Configuration (infrastructure/nginx.conf)
Файл должен лежать в `infrastructure/nginx.conf` и копироваться внутрь контейнера фронтенда.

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

Цель: Обеспечить работу приложения на внешнем хостинге (SnapDeploy) без ручного вмешательства.

### 7.1. Healthcheck (Критично для старта)
SnapDeploy убивает контейнер, если он не ответил "OK" в течение 30–60 секунд. 
*   **Backend:** В `main.py` (FastAPI) обязан быть эндпоинт `/health`, возвращающий `{"status": "ok"}` со статусом 200.
*   **Docker Compose:** В сервисе `backend` должен быть блок `healthcheck`.
    ```yaml
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 30s # Даем время CatBoost загрузить модель в память
    ```

### 7.2. Переменная PORT (Динамический порт)
На SnapDeploy порт **не фиксирован**. Платформа сама назначает свободный порт и передает его в переменной окружения `$PORT`.
*   **Правило:** В `CMD` бэкенда (и в коде FastAPI) нельзя писать жестко `--port 8000`.
*   **Как надо:** Слушать тот порт, который дала платформа.
    ```dockerfile
    # В Dockerfile (Backend)
    CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
    ```
*   **Frontend (Nginx):** Nginx слушает 80 порт внутри. В `docker-compose.yml` проброс `3000:80` остается **только для локальной разработки**. На проде SnapDeploy сам мапит внешний порт на 80 (или тот, что в `$PORT`).

### 7.3. Сборка (Build vs Runtime)
SnapDeploy собирает образ из `Dockerfile` в корне репозитория (или из указанного пути).
*   **Контекст:** При деплое контекст сборки — это корень репозитория (`.`).
*   **Пути:** В `COPY` внутри Dockerfile нельзя использовать `../`. 
    *   *Ошибка:* `COPY ../src/backend .` (упадет с "file not found").
    *   *Правильно:* Структура папок в Git должна быть плоской для сборки, либо Dockerfile лежит рядом с кодом.
    *   *Лучшее решение:* Положить `Dockerfile` **внутрь** папки `src/backend/`, а в `docker-compose.yml` (для локалки) указывать `context: ../src/backend`. На SnapDeploy заливать именно эту папку как отдельный сервис.

### 7.4. "Засыпание" (Sleep / Hibernation)
Бесплатные тарифы (SnapDeploy Free, Render Free) "засыпают" через 15 минут без запросов.
*   **Требование к агенту:** При первом запросе (когда контейнер просыпается) модель может грузиться 20–40 секунд.
*   **Настройка:** В `start_period` у healthcheck (см. п. 8.1) должно стоять **минимум 40 секунд**, иначе платформа "убьет" контейнер раньше, чем CatBoost загрузит веса в память.

## 8. Definition of Done (Обновлено для Cloud)
*   [ ] В `main.py` есть `@app.get("/health")`.
*   [ ] В `docker-compose.yml` у backend есть `healthcheck` со `start_period: 40s`.
*   [ ] В `CMD` бэкенда порт берется из переменной `$PORT` (или стоит дефолт 8000 через `${PORT:-8000}`).
*   [ ] В репозитории нет `COPY ../` в Dockerfile (пути относительные от самого Dockerfile).
*   [ ] `docker compose up --build` работает локально.
*   [ ] `curl http://localhost:8000/health` возвращает `ok`.