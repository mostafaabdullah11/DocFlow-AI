# ==========================================
# DOCFLOW AI - FRONTEND DOCKERFILE
# ==========================================

# ------------------------------------------
# Stage 1: Build React application
# ------------------------------------------

FROM node:24-alpine AS builder

WORKDIR /app

# Install dependencies
COPY frontend/package.json frontend/package-lock.json ./

RUN npm ci --no-audit --no-fund

# Copy frontend source code
COPY frontend/ ./

# Frontend build-time configuration
ARG VITE_API_BASE_URL=/api
ARG VITE_DOCUMENTS_MODE=live

ENV VITE_API_BASE_URL=${VITE_API_BASE_URL} \
    VITE_DOCUMENTS_MODE=${VITE_DOCUMENTS_MODE}

# TypeScript verification and production build
RUN npm run build

# ------------------------------------------
# Stage 2: Production Nginx server
# ------------------------------------------

FROM nginx:stable-alpine AS production

# Nginx configuration
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf

# Production static files
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

# ------------------------------------------
# Frontend health check
# ------------------------------------------

HEALTHCHECK --interval=15s \
    --timeout=5s \
    --start-period=10s \
    --retries=5 \
    CMD wget -q --spider http://127.0.0.1/ || exit 1

# ------------------------------------------
# Start Nginx
# ------------------------------------------

CMD ["nginx", "-g", "daemon off;"]