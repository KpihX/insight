# syntax=docker/dockerfile:1

FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .

# Vite inlines VITE_* variables at build time. Compose passes them as build args
# so the same image can target local, staging or production without a code edit.
ARG VITE_USE_REAL_API=true
ARG VITE_DEBUG_LIVE_EVENTS=false
ARG VITE_API_BASE_URL=http://localhost:8000
ARG VITE_DASHBOARD_ROLE=teacher
ARG VITE_DASHBOARD_STAFF_ID=staff_1
ARG VITE_REFRESH_INTERVAL_MS=15000
ARG VITE_DEMO_CALENDAR_WEEK_START=2026-03-16
ENV VITE_USE_REAL_API=$VITE_USE_REAL_API \
    VITE_DEBUG_LIVE_EVENTS=$VITE_DEBUG_LIVE_EVENTS \
    VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_DASHBOARD_ROLE=$VITE_DASHBOARD_ROLE \
    VITE_DASHBOARD_STAFF_ID=$VITE_DASHBOARD_STAFF_ID \
    VITE_REFRESH_INTERVAL_MS=$VITE_REFRESH_INTERVAL_MS \
    VITE_DEMO_CALENDAR_WEEK_START=$VITE_DEMO_CALENDAR_WEEK_START
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=5 \
  CMD wget -q -O- http://127.0.0.1/ >/dev/null || exit 1
