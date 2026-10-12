# syntax=docker/dockerfile:1
# The reverse proxy (Caddy) with deploy/Caddyfile baked in, so the deployed configuration is
# exactly what was built and reviewed (docker-compose.prod.yml, docs/DEPLOYMENT.md).
FROM caddy:2.11.7-alpine
COPY Caddyfile /etc/caddy/Caddyfile
RUN caddy fmt /etc/caddy/Caddyfile >/dev/null \
    && SITE_ADDRESS=zamor.example caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
