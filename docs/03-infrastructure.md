# 03 — Инфраструктура проекта

## 1. Общая архитектура

Проект состоит из **двух Docker-контейнеров**, работающих в единой Docker-сети:

```
┌──────────────────────────────────────────────────────────┐
│                    Docker Network (bridge)                │
│                                                          │
│  ┌─────────────────────┐         ┌────────────────────┐  │
│  │  pmi-frontend       │         │  pmi-backend       │  │
│  │  Nginx:80           │         │  FastAPI:8000      │  │
│  │                     │         │                    │  │
│  │  index.html         │         │  /predict  (POST)  │  │
│  │  css/               │         │  /health   (GET)   │  │
│  │  js/                │         │  /docs     (GET)   │  │
│  └────────┬────────────┘         └────────┬───────────┘  │
│           │                                │              │
│           │  Nginx proxy                   │              │
│           │  /predict → http://backend:8000│              │
│           └────────────────────────────────┘              │
└──────────────────────────────────────────────────────────┘

Хост (машина пользователя)
  │
  ├─ http://localhost:3000  →  Nginx (frontend)
  │                            │
  │                            ├─ /index.html, /css/*, /js/*  →  статика
  │                            │
  │                            └─ /predict  →  proxy_pass  →  backend:8000/predict
  │
  └─ http://localhost:8000  →  FastAPI (backend, напрямую)
```

**Ключевая идея:** пользователь работает только с фронтендом (`:3000`). Фронтенд через Nginx пробрасывает запросы к API на бэкенд (`:8000`). Пользователь никогда не знает адрес бэкенда.

---

## 2. Файловая структура

```
PMI_docker/
│
├── infrastructure/
│   ├── docker-compose.yml              # ← для SnapDeploy (облако)
│   ├── docker-compose.local.yml        # ← для локальной разработки
│   ├── Dockerfile.backend              # ← образ бэкенда
│   ├── Dockerfile.frontend             # ← образ фронтенда
│   └── nginx.conf                      # ← конфиг Nginx (proxy)
│
├── src/
│   └── backend/
│       ├── api/
│       │   ├── main.py                 # ← FastAPI app, роуты
│       │   ├── schemas.py              # ← Pydantic модели валидации
│       │   ├── predictor.py            # ← загрузка модели, функция predict()
│       │   └── model_components.py     # ← кастомные трансформеры sklearn
│       ├── ml/
│       │   ├── train.py                # ← обучение модели
│       │   └── requirements.txt        # ← catboost, shap, scikit-learn...
│       └── requirements.txt            # ← fastapi, uvicorn, catboost...
│
├── frontend/
│   ├── index.html                      # ← разметка (слайдеры, карточки)
│   ├── css/
│   │   └── style.css                   # ← стили (BEM, палитра SKILL.md)
│   └── js/
│       └── script.js                   # ← Vanilla JS, fetch('/predict'), Chart.js
│
├── data/
│   ├── raw/macro.csv                   # ← синтетические данные
│   └── models/model.pkl                # ← обученный пайплайн (sklearn + CatBoost)
│
├── .env                                # ← переменные окружения
└── .github/workflows/ci-cd.yml         # ← только ruff check (без сборки)
```

---

## 3. Бэкенд (`pmi-backend`)

### 3.1. Что это

FastAPI-сервис на Python 3.11. Загружает ML-модель один раз при старте и отвечает на запросы прогнозирования.

### 3.2. Эндпоинты

| Метод | Путь | Описание |
|---|---|---|
| `GET` | `/health` | Healthcheck для Docker/SnapDeploy. Возвращает `{"status": "ok"}` |
| `POST` | `/predict` | Прогноз PMI по макроэкономическим показателям |
| `GET` | `/docs` | Swagger UI — автоматическая документация FastAPI |

### 3.3. Как работает `/predict`

```
Запрос (JSON):
{
  "inflation": 8.5,
  "key_rate": 16.0,
  "oil_price": 75.0,
  "consumer_confidence": 105.0
}

Пайплайн внутри модели:
  1. RobustScaler — масштабирование (защита от выбросов)
  2. FeatureInteraction — создаёт признак inflation * key_rate
  3. CatBoostRegressor — предсказание

Ответ (JSON):
{
  "predicted_pmi": 49.5,
  "status": "recession",
  "probability": 0.51
}
```

### 3.4. Модель

- Файл: `data/models/model.pkl`
- Содержит: `sklearn.pipeline.Pipeline` → `RobustScaler` + `FeatureInteraction` + `CatBoostRegressor`
- Загружается **один раз** при старте сервера (глобальная переменная)
- Монтируется в контейнер через Volume (не копируется в образ)

### 3.5. Dockerfile.backend

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY src/backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN mkdir -p /app/data/models
COPY src/backend/api/ ./api/
RUN useradd --create-home appuser
USER appuser
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
```

**Почему так:**
- `python:3.11-slim` — минимальный образ, ~150 МБ
- `appuser` — не root (безопасность)
- `${PORT:-8000}` — динамический порт для облака, 8000 по умолчанию
- Модель **не** копируется — монтируется через Volume

---

## 4. Фронтенд (`pmi-frontend`)

### 4.1. Что это

Статический одностраничный сайт (Vanilla JS + HTML + CSS). Раздаётся через Nginx.

### 4.2. Что делает

1. Показывает 4 слайдера: инфляция, ключевая ставка, цена нефти, потребительская уверенность
2. При каждом движении слайдера отправляет `POST /predict` на бэкенд
3. Показывает прогноз PMI + статус (экспансия/рецессия)
4. Рисует график зависимости PMI от выбранного индикатора (Chart.js)

### 4.3. Как общается с бэкендом

```javascript
// script.js — Никогда не хардкодит http://localhost:8000
fetch('/predict', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
        inflation: 8.5,
        key_rate: 16.0,
        oil_price: 75.0,
        consumer_confidence: 105.0
    })
})
```

**Почему `/predict`, а не `http://localhost:8000/predict`:**
- Локально: браузер → Nginx → proxy → backend:8000
- В Docker: браузер → Nginx(container) → proxy → backend(container)
- В облаке: браузер → Nginx → proxy → backend
- **Один и тот же код работает везде**

### 4.4. Dockerfile.frontend

```dockerfile
FROM node:lts-alpine AS builder       # Stage 1: заготовка для сборки
FROM nginx:alpine                      # Stage 2: runtime
COPY frontend/ /usr/share/nginx/html   # Статика
COPY infrastructure/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

**Multi-stage build:** в финальном образе только Nginx + файлы, без Node.js и лишних инструментов.

---

## 5. Nginx — прокси

### 5.1. Файл: `infrastructure/nginx.conf`

```nginx
server {
    listen 80;

    # Статика — отдаёт HTML/CSS/JS напрямую
    location / {
        root /usr/share/nginx/html;
        index index.html;
        try_files $uri $uri/ /index.html;
    }

    # API — пробрасывает на бэкенд
    location /predict {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### 5.2. Что означает

| Блок | Что делает |
|---|---|
| `location /` | Отдаёт статические файлы из `/usr/share/nginx/html` — это `index.html`, `css/`, `js/` |
| `location /predict` | Перенаправляет запрос на `http://backend:8000` — имя `backend` — это имя сервиса в Docker-сети |
| `proxy_set_header` | Передаёт бэкенду реальный IP и протокол пользователя |

**Почему `backend:8000`:** в Docker Compose сервис называется `backend`, и Docker автоматически разрешает это имя в IP контейнера.

---

## 6. Docker Compose

### 6.1. Локальная разработка

**Файл:** `infrastructure/docker-compose.local.yml`

```yaml
services:
  backend:
    build:
      context: .
      dockerfile: infrastructure/Dockerfile.backend
    ports:
      - "8000:8000"          # доступ напрямую с хоста
    volumes:
      - ./data/models:/app/data/models:ro  # модель из хоста
    env_file:
      - .env

  frontend:
    build:
      context: .
      dockerfile: infrastructure/Dockerfile.frontend
    ports:
      - "3000:80"            # браузер → :3000 → Nginx:80
    depends_on:
      - backend
```

**Запуск:** `docker compose -f infrastructure/docker-compose.local.yml up --build`

### 6.2. Облако (SnapDeploy)

**Файл:** `infrastructure/docker-compose.yml` — идентичная структура, но без прямого доступа к :8000.

SnapDeploy сам:
1. Получает вебхук от GitHub при пуше в `main`
2. Клонирует репозиторий
3. Собирает образы из `infrastructure/Dockerfile.backend` и `infrastructure/Dockerfile.frontend`
4. Разворачивает контейнеры

---

## 7. Сеть и связность

```
Интернет
  │
  │  http://localhost:3000  (локально)
  │  http://your-domain.com (облако)
  │
  ▼
Nginx (порт 80 внутри контейнера)
  │
  ├─ /index.html, /css/*, /js/*  →  файлы из frontend/
  │
  └─ /predict  →  proxy_pass  →  http://backend:8000/predict
                        │
                        ▼
                  FastAPI (порт 8000 внутри контейнера)
                        │
                        ├─ POST /predict  →  ML-модель
                        ├─ GET  /health   →  healthcheck
                        └─ GET  /docs     →  Swagger
```

**Docker Bridge Network:**
- Оба контейнера в одной сети → видят друг друга по имени сервиса
- `frontend` видит `backend:8000`
- `backend` не нужен снаружи (кроме healthcheck)

---

## 8. Переменные окружения

**Файл:** `.env` (в корне репозитория)

```
MODEL_PATH=/app/data/models/model.pkl
```

- `MODEL_PATH` — путь к модели внутри контейнера
- Бэкенд читает из `os.environ.get("MODEL_PATH", ...)`
- Передается через `env_file` в docker-compose

---

## 9. Healthcheck и SnapDeploy

SnapDeploy убивает контейнер, если `/health` не отвечает за 30-60 секунд.

```yaml
healthcheck:
  test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
  interval: 10s
  timeout: 5s
  retries: 5
  start_period: 40s    # CatBoost грузится 20-40 секунд
```

**start_period: 40s** — даёт время на загрузку модели в память. Без этого SnapDeploy убьёт контейнер до того, как модель загрузится.

---

## 10. CI/CD

**Файл:** `.github/workflows/ci-cd.yml`

```yaml
jobs:
  quality:
    # ruff check src/ frontend/ scripts
    # ruff format --check src/ frontend/ scripts/
```

**Только линтинг.** Без сборки Docker-образов — это делает SnapDeploy через вебхук GitHub при каждом пуше в `main`.

---

## 11. Итоговая схема

```
┌──────────────────────────────────────────────────────────────┐
│                       GitHub (main)                          │
│                              │                               │
│                              ▼                               │
│                    Вебхук SnapDeploy                         │
│                              │                               │
│                              ▼                               │
│                    docker compose up                         │
│                              │                               │
│              ┌───────────────┼───────────────┐               │
│              │               │               │               │
│              ▼               ▼               ▼               │
│    Dockerfile.backend  Dockerfile.frontend  docker-compose  │
│         │                   │                │              │
│         ▼                   ▼                ▼              │
│    pmi-backend         pmi-frontend       Docker Network   │
│    FastAPI:8000        Nginx:80            (bridge)        │
│         │                   │                           │   │
│         │                   │  /predict → backend:8000   │   │
│         │                   │                            │   │
│         ▼                   ▼                            │   │
│    model.pkl          index.html +                       │   │
│    (Volume)           script.js + style.css              │   │
│                          │                               │   │
│                          ▼                               │   │
│                    Браузер :3000                         │   │
└──────────────────────────────────────────────────────────────┘
```
