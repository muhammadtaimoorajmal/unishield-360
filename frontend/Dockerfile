# syntax=docker/dockerfile:1
#
# UniShield 360 web app image (Next.js standalone server). Build from frontend/:
#
#   docker build -t unishield-frontend frontend
#
# By default the app calls the API on its own origin (/api/...), which is how the
# Compose stack serves it behind the reverse proxy. Pass a different base URL with
#   --build-arg NEXT_PUBLIC_API_URL=https://api.example.edu
# NEXT_PUBLIC_ values are fixed when the image is built.

ARG NODE_VERSION=22

FROM node:${NODE_VERSION}-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:${NODE_VERSION}-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
ARG NEXT_PUBLIC_API_URL=""
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:${NODE_VERSION}-alpine AS runtime
ARG VERSION=dev
LABEL org.opencontainers.image.title="UniShield 360 web app" \
      org.opencontainers.image.description="UniShield 360 dashboard: monitoring, violations review and attendance" \
      org.opencontainers.image.source="https://github.com/muhammadtaimoorajmal/unishield-360" \
      org.opencontainers.image.licenses="AGPL-3.0-only" \
      org.opencontainers.image.version="${VERSION}"
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
WORKDIR /app
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:3000/login"]
CMD ["node", "server.js"]
