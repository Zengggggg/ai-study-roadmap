FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
COPY gateway/nginx.conf /etc/nginx/conf.d/default.conf
USER 101
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 CMD wget -q -O - http://127.0.0.1:8080/health/live || exit 1
