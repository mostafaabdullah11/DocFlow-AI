
# ==========================================
# DOCFLOW AI - BACKEND DOCKERFILE
# ==========================================

FROM python:3.12-slim

# ------------------------------------------
# Python runtime configuration
# ------------------------------------------

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/backend \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DOCFLOW_ENABLE_LLM=0

WORKDIR /app

# ------------------------------------------
# System and OCR dependencies
# ------------------------------------------

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        tesseract-ocr-ara \
        libgl1 \
        libglib2.0-0 \
        libgomp1 \
        libpq5 \
        curl \
        ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# ------------------------------------------
# Python dependencies
# ------------------------------------------

COPY backend/requirements.txt /app/backend/requirements.txt
COPY ai/requirements.txt /app/ai/requirements.txt

RUN python -m pip install \
    --no-cache-dir \
    --retries 10 \
    --timeout 180 \
    -r /app/backend/requirements.txt \
    -r /app/ai/requirements.txt

# ------------------------------------------
# Application source code
# ------------------------------------------

COPY backend/ /app/backend/
COPY ai/ /app/ai/

# ------------------------------------------
# Non-root runtime user
# ------------------------------------------

RUN useradd --create-home --uid 10001 appuser && \
    chown -R appuser:appuser /app

USER appuser

WORKDIR /app/backend

# ------------------------------------------
# Application port
# ------------------------------------------

EXPOSE 8000

# ------------------------------------------
# Container health check
# ------------------------------------------

HEALTHCHECK --interval=15s \
    --timeout=5s \
    --start-period=30s \
    --retries=5 \
    CMD curl --fail --silent http://127.0.0.1:8000/health || exit 1

# ------------------------------------------
# FastAPI application startup
# ------------------------------------------

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
