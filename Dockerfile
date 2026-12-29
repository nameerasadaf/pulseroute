# Stage 1: Build React + Vite frontend
FROM node:20-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Same-origin deployment: keep VITE_API_URL empty so /api/* hits the FastAPI host directly
ENV VITE_API_URL=""
RUN npm run build

# Stage 2: Lightweight same-origin FastAPI + static SPA runtime (non-root)
FROM python:3.11-slim AS runtime
WORKDIR /app/backend

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    DEMO_RUNTIME_DIR=/tmp/pulseroute-demo-runtime \
    PORT=8000

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code ONLY (zero .env, zero local stores, zero certs)
COPY backend/main.py backend/security.py backend/assistant.py backend/matching.py backend/seed_data.py ./
COPY backend/app/ ./app/
COPY backend/scripts/build_demo_showcase.py backend/scripts/start_public_demo.sh ./scripts/
RUN chmod +x ./scripts/start_public_demo.sh

# Copy built frontend static assets
COPY --from=frontend-builder /app/frontend/dist /app/frontend/dist

# Run as unprivileged user
RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /tmp/pulseroute-demo-runtime /app/backend/data/private_documents \
    && chown -R appuser:appuser /app /tmp/pulseroute-demo-runtime
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python3 -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\",\"8000\")}/api/health', timeout=3)"

CMD ["./scripts/start_public_demo.sh"]
