# syntax=docker/dockerfile:1
#
# Production image for the Zamor (AthleteOS) web app: a Next.js standalone server.
#
#   docker build -t zamor-frontend --build-arg API_URL=http://backend:8000 frontend
#   docker run --rm -p 3000:3000 zamor-frontend
#
# API_URL (the backend origin; server-side only, never sent to the browser) is a BUILD argument:
# Next.js evaluates the `/api/:path*` rewrite in next.config.ts during `next build` and writes the
# destination into the build output, so changing the backend address means rebuilding the image.
# The same value is set as the runtime ENV so the streaming Apple Health import route
# (src/app/api/v1/imports/apple-health/route.ts), which reads API_URL per request, points at the
# same backend. Overriding API_URL with `docker run -e` changes only that route; don't.
#
# Optional public build arguments (frontend/README.md "Public contact settings"):
# NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL and NEXT_PUBLIC_INSTAGRAM_HANDLE are inlined into the client
# bundle by `next build`; unset means the landing page hides those lines. They are public by
# design, never secrets, and changing them needs a rebuild.
#
#   docker build --build-arg NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL=privacy@example.com \
#                --build-arg NEXT_PUBLIC_INSTAGRAM_HANDLE=zamor.app ... frontend
#
# No secrets go into this image: the frontend has none, and .dockerignore keeps .env* out of the
# build context.

ARG NODE_IMAGE=node:24.13.0-alpine3.23

# ---- deps: install exactly what package-lock.json says ------------------------------------------
FROM ${NODE_IMAGE} AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# ---- build: next build with output "standalone" -------------------------------------------------
FROM ${NODE_IMAGE} AS build
WORKDIR /app
ARG API_URL=http://backend:8000
ARG NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL=""
ARG NEXT_PUBLIC_INSTAGRAM_HANDLE=""
ENV API_URL=${API_URL} \
    NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL=${NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL} \
    NEXT_PUBLIC_INSTAGRAM_HANDLE=${NEXT_PUBLIC_INSTAGRAM_HANDLE} \
    NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# ---- runtime: only the standalone server, its static assets and public/ -------------------------
FROM ${NODE_IMAGE} AS runtime
WORKDIR /app
ARG API_URL=http://backend:8000
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    API_URL=${API_URL} \
    HOSTNAME=0.0.0.0 \
    PORT=3000

COPY --from=build --chown=node:node /app/public ./public
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static

USER node
EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD wget -q -O /dev/null "http://127.0.0.1:${PORT}/" || exit 1

CMD ["node", "server.js"]
