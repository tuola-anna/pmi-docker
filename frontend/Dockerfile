FROM node:lts-alpine AS builder
WORKDIR /app
# В будущем: COPY frontend/ . && npm install && npm run build

FROM nginx:alpine
LABEL maintainer="pmi-ml-service"

COPY frontend/ /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
