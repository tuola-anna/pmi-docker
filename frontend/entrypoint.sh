#!/bin/sh
# Подставляем BACKEND_URL из переменной окружения в runtime
BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"
echo "[$(date)] Injecting BACKEND_URL=$BACKEND_URL"
echo "window.BACKEND_URL = '${BACKEND_URL}';" > /usr/share/nginx/html/config.js
echo "[$(date)] config.js created: $(cat /usr/share/nginx/html/config.js)"
exec nginx -g 'daemon off;'
