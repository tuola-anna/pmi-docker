FROM node:lts-alpine AS builder
WORKDIR /app
# В будущем: COPY . . && npm install && npm run build

FROM nginx:alpine
LABEL maintainer="pmi-ml-service"

COPY . /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
