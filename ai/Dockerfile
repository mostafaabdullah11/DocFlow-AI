# ==========================================
# DOCFLOW AI - AI TEST DOCKERFILE
# ==========================================

FROM python:3.12-slim

# ------------------------------------------
# Python and AI configuration
# ------------------------------------------

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DOCFLOW_ENABLE_LLM=0

WORKDIR /app

# ------------------------------------------
# OCR and image processing dependencies
# ------------------------------------------

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        libgl1 \
        libglib2.0-0 \
        libgomp1 \
        ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# ------------------------------------------
# Python dependencies
# ------------------------------------------

COPY ai/requirements.txt /app/requirements.txt

RUN python -m pip install \
    --no-cache-dir \
    --retries 10 \
    --timeout 180 \
    -r /app/requirements.txt

# ------------------------------------------
# AI source code and test fixtures
# ------------------------------------------

COPY ai/ /app/ai/
COPY ai-eval/ /app/ai-eval/
COPY docs/ai/ /app/docs/ai/

# ------------------------------------------
# Test artifacts and non-root user
# ------------------------------------------

RUN useradd --create-home --uid 10001 aiuser && \
    mkdir -p /app/test-artifacts && \
    chown -R aiuser:aiuser /app

USER aiuser

# ------------------------------------------
# Automated AI tests
# ------------------------------------------

# Keep Tesseract single-threaded in CI to avoid OpenMP oversubscription
# on CPU-constrained runners. The application OCR timeout stays unchanged.
ENV OMP_THREAD_LIMIT=1

CMD ["python", "-m", "pytest", "-q", "-ra", "ai/tests", "--junitxml=/app/test-artifacts/ai-tests.xml"]