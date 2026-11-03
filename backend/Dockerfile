
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend

# Install OCR system dependencies

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        tesseract-ocr \
        curl && \
    rm -rf /var/lib/apt/lists/*


# Install Backend dependencies
COPY backend/requirements.txt /app/backend/requirements.txt

RUN python -m pip install \
    --retries 15 \
    --timeout 300 \
    --no-cache-dir \
    -r /app/backend/requirements.txt
# Copy Backend and AI modules
COPY backend/ /app/backend/
COPY ai/ /app/ai/

# Install AI dependencies
RUN if [ -f /app/ai/requirements.txt ]; then \
        python -m pip install --no-cache-dir \
        -r /app/ai/requirements.txt; \
    fi

# Run as non-root user
RUN useradd --create-home --uid 10001 appuser && \
    chown -R appuser:appuser /app

USER appuser

WORKDIR /app/backend

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD curl --fail http://127.0.0.1:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
