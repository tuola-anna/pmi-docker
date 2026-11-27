FROM node:lts-alpine AS builder
WORKDIR /app

FROM nginx:alpine
LABEL maintainer="pmi-ml-service"

COPY . /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
