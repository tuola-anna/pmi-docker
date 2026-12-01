# Деплой PMI Forecasting на SnapDeploy

---

## 0. Структура проекта и правила путей

### 0.1. Структура репозитория

```
PMI_docker/
├── backend/                    # ← build context для backend-контейнера
│   ├── Dockerfile              #   SnapDeploy строит образ из этой папки
│   ├── requirements.txt        #   COPY ищет файлы относительно этой папки
│   ├── api/                    #
│   └── data/
│       └── models/
│           └── model.pkl       # ← модель должна быть здесь для COPY
├── frontend/                   # ← build context для frontend-контейнера
│   ├── Dockerfile              #   SnapDeploy строит образ из этой папки
│   ├── index.html
│   ├── css/
│   ├── js/
│   └── nginx.conf
├── infrastructure/
│   ├── docker-compose.yml      #   для локального запуска
│   └── docker-compose.local.yml
├── data/
│   └── models/
│       └── model.pkl           # ← исходная модель (не копируется в образ)
└── .gitignore
```

### 0.2. Build context — ключевое понятие

SnapDeploy использует **директорию с Dockerfile как build context**. Это значит:

| Файл | Build context | Что Docker ищет по `COPY path` |
|---|---|---|
| `backend/Dockerfile` | `backend/` | `COPY requirements.txt` → `backend/requirements.txt` |
| `backend/Dockerfile` | `backend/` | `COPY data/models/model.pkl` → `backend/data/models/model.pkl` |
| `frontend/Dockerfile` | `frontend/` | `COPY . /usr/share/nginx/html/` → всё содержимое `frontend/` |

**Правило:** пути в `COPY` — **относительны build context**, а не корня репозитория.

### 0.3. Распространённые ошибки

| Ошибка | Почему не работает | Как исправить |
|---|---|---|
| `COPY backend/requirements.txt` при контексте `backend/` | Docker ищет `backend/backend/requirements.txt` | `COPY requirements.txt .` |
| `COPY data/models/model.pkl` при контексте `backend/`, но файл в `data/models/` | Docker ищет `backend/data/models/model.pkl`, а он в корне репо | Скопировать в `backend/data/models/model.pkl` |
| `./data/models:/app/data/models` в volume | SnapDeploy **не поддерживает volume mounts** | Копировать модель через `COPY` в Dockerfile |
| `WORKDIR /app` игнорируется | SnapDeploy может запускать контейнер с другим WORKDIR | Использовать `ENV MODEL_PATH=...` в Dockerfile |

### 0.4. ENV vs переменные окружения

| Механизм | Где задаётся | Когда работает | Можно ли переопределить |
|---|---|---|---|
| `ENV` в Dockerfile | В Dockerfile | Всегда, встроено в образ | Да, через панель SnapDeploy |
| Переменные в панели | Панель SnapDeploy | Только если указаны | Да, в панели |
| `.env` файл | Локально | Только локально (`env_file`) | Нет — SnapDeploy не читает `.env` |

**Рекомендация:** используй `ENV` в Dockerfile для значений по умолчанию (`MODEL_PATH`), а в панели SnapDeploy — только для специфичных для окружения значений (`BACKEND_URL`).

### 0.5. Volume mounts — только локально

| Среда | Volume mounts |
|---|---|
| Локально (`docker compose`) | Работают: `./data/models:/app/data/models:ro` |
| SnapDeploy | **Не работают** — SnapDeploy не поддерживает монтирование файлов |

Для облачного деплоя все файлы должны быть **встроены в образ** через `COPY`.

---

## 1. Подготовка репозитория

### 1.1. Убедись, что все файлы закоммичены

```bash
# В корне репозитория (PMI_docker/)
git add backend/Dockerfile
git add backend/api/main.py
git add backend/data/models/model.pkl
git add frontend/Dockerfile
git add .gitignore
git commit -m "fix: prepare for SnapDeploy deployment"
git push origin main
```

### 1.2. Проверь ключевые файлы

| Файл | Что должно быть |
|---|---|
| `backend/Dockerfile` | `ENV MODEL_PATH=/app/data/models/model.pkl` + `COPY data/models/model.pkl` |
| `backend/api/main.py` | `CORSMiddleware` с `allow_origins=["*"]` |
| `backend/data/models/model.pkl` | Файл модели (внутри папки `backend/`) |
| `frontend/Dockerfile` | `COPY . /usr/share/nginx/html/` + генерация `config.js` |
| `.gitignore` | Без строки `data/models/*.pkl` |

---

## 2. Создание двух контейнеров в SnapDeploy

### 2.1. Контейнер Backend

1.  В панели SnapDeploy нажми **Create Container**
2.  Выбери репозиторий `tuola-anna/pmi-docker`
3.  Ветка: **main**
4.  Build context: **backend**
5.  Start command: `uvicorn api.main:app --host 0.0.0.0 --port $PORT`

#### Environment Variables (Backend)

| Key | Value |
|---|---|
| `MODEL_PATH` | `/app/data/models/model.pkl` |

#### Healthcheck

SnapDeploy автоматически считывает `HEALTHCHECK` из Dockerfile. Если нет — укажи:

```
GET /health
```

#### Domain

После деплоя SnapDeploy выдаст URL, например:
```
https://pmi-backend-xxxxx.containers.snapdeploy.app
```

**Запомни этот URL** — он понадобится для фронтенда.

---

### 2.2. Контейнер Frontend

1.  Создай ветку `frontend`:

    ```bash
    git checkout -b frontend
    git push origin frontend
    git checkout main
    ```

2.  В SnapDeploy нажми **Create Container**
3.  Выбери репозиторий `tuola-anna/pmi-docker`
4.  Ветка: **frontend**
5.  Build context: **frontend**
6.  Start command: `nginx -g 'daemon off;'`

#### Environment Variables (Frontend)

| Key | Value |
|---|---|
| `BACKEND_URL` | `https://pmi-backend-xxxxx.containers.snapdeploy.app` |

**Важно:** замени `pmi-backend-xxxxx` на реальный URL бэкенда из шага 2.1.

---

## 3. Проверка связи

### 3.1. Бэкенд

```bash
curl https://pmi-backend-xxxxx.containers.snapdeploy.app/health
# Ожидаемый ответ: {"status":"ok"}
```

### 3.2. Фронтенд

Открой в браузере URL фронтенда. Введи значения слайдеров → нажми **Predict**.

Если видишь ошибку — проверь:
1.  `BACKEND_URL` во frontend-контейнере — совпадает с URL бэкенда
2.  CORS в `backend/api/main.py` — `allow_origins=["*"]`
3.  Модель в `backend/data/models/model.pkl` — закоммичена и пушнута

---

## 4. Обновление кода

### 4.1. Изменения бэкенда

```bash
# Вносишь изменения в main.py, predictor.py и т.д.
git add backend/
git commit -m "update backend"
git push origin main
```

SnapDeploy автоматически пересоберёт образ.

### 4.2. Изменения фронтенда

```bash
git checkout frontend
# Вносишь изменения в index.html, css/, js/
git add frontend/
git commit -m "update frontend"
git push origin frontend
git checkout main
```

SnapDeploy автоматически пересоберёт фронтенд-образ.

---

## 5. Troubleshooting

| Проблема | Решение |
|---|---|
| `Model file not found` | Проверь `ENV MODEL_PATH=/app/data/models/model.pkl` в Dockerfile и что `backend/data/models/model.pkl` закоммичен |
| `{"detail":"Not Found"}` | Проверь CORS в `main.py` и что `BACKEND_URL` во frontend совпадает с URL бэкенда |
| Frontend не показывает график | Открой DevTools → Console → проверь, что `BACKEND_URL` не `localhost` |
| Container crashed on startup | Проверь логи в панели SnapDeploy → убедись, что `MODEL_PATH` указан верно |
| "Repository already linked" | Привяжи ветку `frontend` к frontend-контейнеру, а `main` к backend |
