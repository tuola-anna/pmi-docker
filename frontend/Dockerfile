FROM node:lts-alpine AS builder
WORKDIR /app

FROM nginx:alpine
LABEL maintainer="pmi-ml-service"

COPY . /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Подставляем BACKEND_URL из окружения
RUN echo 'window.BACKEND_URL = "${BACKEND_URL:-http://localhost:8000}";' > /usr/share/nginx/html/config.js && \
    sed -i '1s|<head>|<head><script src="config.js"></script>|' /usr/share/nginx/html/index.html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
