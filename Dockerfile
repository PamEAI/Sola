# Frontend build stage
FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
# 国内网络直连 registry.npmjs.org 常超时，改用 npmmirror 镜像源
RUN npm config set registry https://registry.npmmirror.com && npm install --legacy-peer-deps

COPY . .
RUN npm run build

# Production stage with nginx
FROM nginx:alpine

COPY --from=builder /app/dist /usr/share/nginx/html

# Custom nginx config template for SPA.
# Environment variables BACKEND_HOST and BACKEND_PORT are substituted at runtime.
RUN echo 'server { \
    listen 80; \
    server_name localhost; \
    root /usr/share/nginx/html; \
    index index.html; \
    client_max_body_size 2G; \
    location / { \
        try_files $uri $uri/ /index.html; \
    } \
    location = /index.html { \
        etag off; \
        if_modified_since off; \
        add_header Cache-Control "no-store, no-cache, must-revalidate, proxy-revalidate" always; \
        add_header Pragma "no-cache" always; \
        add_header Expires "0" always; \
        try_files $uri =404; \
    } \
    location /api/ { \
        resolver 127.0.0.11 valid=10s; \
        set $backend "${BACKEND_HOST}"; \
        proxy_pass http://$backend:${BACKEND_PORT}$request_uri; \
        proxy_set_header Host $host; \
        proxy_set_header X-Real-IP $remote_addr; \
        proxy_http_version 1.1; \
        proxy_set_header Connection ""; \
        proxy_buffering off; \
        proxy_cache off; \
        proxy_read_timeout 3600s; \
        proxy_send_timeout 3600s; \
        chunked_transfer_encoding on; \
        client_max_body_size 2G; \
    } \
    location /socket.io/ { \
        resolver 127.0.0.11 valid=10s; \
        set $backend "${BACKEND_HOST}"; \
        proxy_pass http://$backend:${BACKEND_PORT}$request_uri; \
        proxy_set_header Host $host; \
        proxy_set_header X-Real-IP $remote_addr; \
        proxy_http_version 1.1; \
        proxy_set_header Upgrade $http_upgrade; \
        proxy_set_header Connection "upgrade"; \
        proxy_buffering off; \
        proxy_cache off; \
        proxy_read_timeout 3600s; \
        proxy_send_timeout 3600s; \
    } \
}' > /etc/nginx/conf.d/default.conf.template

COPY docker-entrypoint.sh /docker-entrypoint-custom.sh
RUN chmod +x /docker-entrypoint-custom.sh

EXPOSE 80

ENTRYPOINT ["/docker-entrypoint-custom.sh"]
CMD ["nginx", "-g", "daemon off;"]
