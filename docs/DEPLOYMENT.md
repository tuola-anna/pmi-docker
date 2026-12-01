# Деплой PMI Forecasting на SnapDeploy

## 1. Архитектура

Проект состоит из двух контейнеров:
- **Backend** (`pmi-backend`) — FastAPI + CatBoost, порт 8000
- **Frontend** (`pmi-frontend`) — Nginx (статика), порт 80

Оба контейнера в разных доменах SnapDeploy:
- Backend: `https://pmi-backend-105b6.containers.snapdeploy.app`
- Frontend: `https://pmi-frontend-105b6.containers.snapdeploy.app`

## 2. Структура веток

| Ветка | Назначение | Привязка в SnapDeploy |
|-------|-----------|----------------------|
| `main` | Backend-код | Контейнер бэкенда |
| `frontend` | Frontend-код | Контейнер фронтенда |

## 3. GitHub Actions CI/CD

**Файл:** `.github/workflows/ci-cd.yml`

```yaml
name: CI/CD

on:
  push:
    branches: [main, frontend]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install dependencies
        run: pip install ruff
      - name: Lint with ruff
        run: ruff check backend/
```

**Зачем:** Только линтинг Python-кода. Сборку и деплой делает SnapDeploy самостоятельно.

## 4. SnapDeploy — как работает

При каждом пуше в привязанную ветку SnapDeploy:
1. Клонирует репозиторий
2. Собирает образ из `backend/Dockerfile` или `frontend/Dockerfile`
3. Запускает контейнер с собранным образом
4. Проверяет healthcheck

**Важно:** SnapDeploy привязывает ветку к контейнеру:
- `main` → бэкенд-контейнер
- `frontend` → фронтенд-контейнер

## 5. docker-compose.yml (для SnapDeploy)

**Файл:** `infrastructure/docker-compose.yml`

```yaml
services:
  backend:
    build:
      context: backend
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    volumes:
      - ./data/models:/app/data/models:ro
    env_file:
      - .env
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 40s

  frontend:
    build:
      context: frontend
      dockerfile: Dockerfile
    ports:
      - "3000:80"
    depends_on:
      - backend
```

**Зачем нужен:** Для локального запуска. SnapDeploy его **не использует** — он собирает образы напрямую из Dockerfile при пуше.

## 6. CORS — проблема и решение

### Проблема
Бэкенд и фронтенд работают на **разных доменах** SnapDeploy. Браузер блокирует запросы с одного домена на другой (CORS policy).

### Решение — `backend/api/main.py`

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],        # Разрешить все домены
    allow_credentials=False,    # Критично: False, иначе wildcard игнорируется
    allow_methods=["*"],        # Все HTTP-методы
    allow_headers=["*"],        # Все заголовки
)
```

**Ключевой момент:** `allow_credentials=False` обязателен при `allow_origins=["*"]`. Если поставить `True`, FastAPI игнорирует wildcard и CORS не работает.

## 7. Проблемы с портами

### Проблема 1: Healthcheck жёстко привязан к порту 8000

**Было:**
```dockerfile
HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=40s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1
```

SnapDeploy назначает **динамический порт** через переменную `$PORT`. Healthcheck проверял порт 8000 — контейнер падал.

**Стало:**
```dockerfile
HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=40s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:${PORT:-8000}/health')" || exit 1
```

### Проблема 2: CMD бэкенда

```dockerfile
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
```

Используется `${PORT:-8000}` — если переменная не задана, порт 8000 по умолчанию.

## 8. BACKEND_URL — подстановка в runtime

### Проблема
Docker environment-переменные доступны только внутри контейнера. Браузер их не видит. `RUN` в Dockerfile выполняется при сборке, а не при запуске.

### Решение — entrypoint.sh

**Файл:** `frontend/entrypoint.sh`

```sh
#!/bin/sh
BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"
echo "[$(date)] Injecting BACKEND_URL=$BACKEND_URL"
echo "window.BACKEND_URL = '${BACKEND_URL}';" > /usr/share/nginx/html/config.js
echo "[$(date)] config.js created: $(cat /usr/share/nginx/html/config.js)"
exec nginx -g 'daemon off;'
```

**Dockerfile:**
```dockerfile
COPY entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh
ENTRYPOINT ["/docker-entrypoint.sh"]
```

**index.html:**
```html
<script src="config.js"></script>
```

**script.js:**
```js
const API_ENDPOINT = window.BACKEND_URL ? window.BACKEND_URL + '/predict' : '/predict';
```

### Как работает
1. SnapDeploy запускает контейнер с переменной `BACKEND_URL=https://pmi-backend-105b6.containers.snapdeploy.app`
2. `entrypoint.sh` читает переменную и генерирует `config.js`
3. `index.html` подгружает `config.js`
4. `script.js` использует `window.BACKEND_URL` для fetch-запросов

## 9. Rate limiting — 429 Too Many Requests

### Проблема
`updateChart()` делает 30 fetch-запросов подряд. SnapDeploy rate-limitит запросы.

### Решение — задержка между запросами

```js
for (let i = 0; i < labels.length; i++) {
    // ...
    if (i > 0) {
        await new Promise(resolve => setTimeout(resolve, 200));
    }
    // fetch...
}
```

200мс между запросами — 30 запросов ≈ 6 секунд, но без 429.

## 10. Nginx — отключение кэширования

**Файл:** `frontend/nginx.conf`

```nginx
location = /config.js {
    root /usr/share/nginx/html;
    add_header Cache-Control "no-cache, no-store, must-revalidate";
    add_header Pragma "no-cache";
    add_header Expires "0";
    default_type application/javascript;
}
```

`config.js` генерируется в runtime, браузер не должен его кэшировать.

## 11. Полный процесс деплоя

1. **Изменить код** (backend или frontend)
2. **Закоммитить в нужную ветку:**
   - Backend → `main`
   - Frontend → `frontend`
3. **Запушить:** `git push origin main` (или `frontend`)
4. **Дождаться пересборки SnapDeploy** (посмотреть в панели)
5. **Перезапустить контейнер**, если нужно (не новый деплой, а restart)
6. **Проверить:**
   - Логи контейнера в панели SnapDeploy
   - Console браузера: `window.BACKEND_URL`
   - Network: заголовки `Access-Control-Allow-Origin`

## 12. Чек-лист проблем

| Проблема | Причина | Решение |
|----------|---------|---------|
| `BACKEND_URL is not defined` | config.js не сгенерирован | Проверить логи entrypoint.sh |
| CORS blocked | `allow_credentials=True` + wildcard | Поставить `False` |
| 429 Too Many Requests | Слишком много запросов | Добавить задержку 200мс |
| Контейнер упал | Healthcheck на жёстком порту | Использовать `${PORT:-8000}` |
| Статический config.js | Кэширование браузером | Cache-Control no-store |
