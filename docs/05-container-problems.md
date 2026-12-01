# Проблемы контейнеров PMI и решения

---

## 1. Динамические порты (PORT)

**Проблема:** SnapDeploy не мапит фиксированный порт. Платформа назначает случайный порт и передаёт через переменную `$PORT`. В Dockerfile HEALTHCHECK жёстко проверял `localhost:8000` — контейнер падал, потому что сервер слушал другой порт.

**Решение:** Использовать `${PORT:-8000}` везде, где указывается порт.

```dockerfile
# CMD — бэкенд слушает динамический порт
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

# HEALTHCHECK — проверяет тот же динамический порт
HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=40s \
  CMD sh -c "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:${PORT:-8000}/health')\"" || exit 1
```

---

## 2. BACKEND_URL — подстановка в runtime

**Проблема:** Фронтенд и бэкенд на разных доменах SnapDeploy. Браузер не видит Docker-переменные окружения. Хардкодить URL в JS нельзя — он разный на продакшене и локально.

**Решение:** Три файла работают вместе:

**`frontend/entrypoint.sh`** — генерирует `config.js` при старте контейнера:
```sh
BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"
echo "window.BACKEND_URL = '${BACKEND_URL}';" > /usr/share/nginx/html/config.js
exec nginx -g 'daemon off;'
```

**`frontend/index.html`** — подгружает сгенерированный файл:
```html
<script src="config.js"></script>
```

**`frontend/js/script.js`** — использует переменную:
```js
const API_ENDPOINT = window.BACKEND_URL + '/predict';
```

**Переменная задаётся в панели SnapDeploy** для frontend-контейнера:
- `BACKEND_URL` = `https://pmi-backend-105b6.containers.snapdeploy.app`

---

## 3. CORS — кросс-доменные запросы

**Проблема:** Бэкенд на `pmi-backend-105b6.containers.snapdeploy.app`, фронтенд на `pmi-frontend-105b6.containers.snapdeploy.app`. Браузер блокирует запросы с одного домена на другой.

**Решение:** Два слоя защиты в `backend/api/main.py`:

```python
# 1. CORSMiddleware — для нормальных ответов
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,   # Критично: False при wildcard
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. Middleware — для всех ответов, включая ошибки
@app.middleware("http")
async def add_cors_headers(request, call_next):
    response = await call_next(request)
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "*"
    return response
```

Второй middleware гарантирует, что даже если FastAPI вернёт ошибку (500, 503), заголовок `Access-Control-Allow-Origin: *` будет в ответе.

---

## 4. Rate limiting — 429 Too Many Requests

**Проблема:** `updateChart()` рисовал график, делая fetch-запрос на каждый шаг слайдера (30 запросов подряд). SnapDeploy rate-limitит запросы — начинался бан.

**Решение:** Убрал N запросов из `updateChart()`. Теперь:
- **Кнопка «Рассчитать»** → 1 запрос → получает PMI для текущего значения
- **График** → показывает точку на оси без дополнительных запросов

Итого: **1 запрос на клик** вместо 31.

---

## 5. Модель — путь внутри контейнера

**Проблема:** SnapDeploy не поддерживает volume mounts (`./data/models:/app/data/models`). Модель должна быть внутри образа.

**Решение:** Модель копируется в Dockerfile через `COPY`, а путь задаётся через `ENV`:

```dockerfile
RUN mkdir -p /app/data/models
COPY data/models/model.pkl /app/data/models/model.pkl
ENV MODEL_PATH=/app/data/models/model.pkl
```

В панели SnapDeploy для backend-контейнера:
- `MODEL_PATH` = `/app/data/models/model.pkl`

---

## 6. Nginx кэш — `config.js`

**Проблема:** `config.js` генерируется в runtime, но браузер кэшировал старую версию.

**Решение:** В `frontend/nginx.conf`:

```nginx
location = /config.js {
    add_header Cache-Control "no-cache, no-store, must-revalidate";
    add_header Pragma "no-cache";
    add_header Expires "0";
    default_type application/javascript;
}
```

---

## 7. Валидация входных данных

**Проблема:** HTML `type="number"` не блокирует ручной ввод — можно ввести значения вне диапазона, заданного в `dataset-generation-skill.md`.

**Решение:** Два уровня в `frontend/js/script.js`:
- `blur` на input — сбрасывает значение к ближайшей границе
- `getPayload()` — проверяет границы перед отправкой и показывает ошибку

---

## Итоговая таблица

| # | Проблема | Файл | Решение |
|---|----------|------|---------|
| 1 | Динамические порты | `backend/Dockerfile` | `${PORT:-8000}` в CMD и HEALTHCHECK |
| 2 | Backend URL | `entrypoint.sh`, `index.html`, `script.js` | Генерация `config.js` в runtime, переменная в панели SnapDeploy |
| 3 | CORS | `backend/api/main.py` | CORSMiddleware + middleware для всех ответов |
| 4 | 429 Too Many Requests | `frontend/js/script.js` | 1 запрос вместо N, график без fetch |
| 5 | Модель в контейнере | `backend/Dockerfile` | COPY + ENV MODEL_PATH |
| 6 | Кэш config.js | `frontend/nginx.conf` | Cache-Control: no-store |
| 7 | Валидация input | `frontend/js/script.js` | blur-обработчик + проверка в getPayload() |
