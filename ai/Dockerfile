
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DOCFLOW_ENABLE_LLM=0

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        tesseract-ocr \
        libgl1 \
        libglib2.0-0 && \
    rm -rf /var/lib/apt/lists/*

COPY ai/requirements.txt /app/requirements.txt

RUN python -m pip install --no-cache-dir --upgrade pip

RUN python -m pip install \
    --no-cache-dir \
    --retries 10 \
    --timeout 120 \
    -r requirements.txt

COPY ai/ /app/ai/
COPY ai-eval/ /app/ai-eval/

CMD ["python", "-m", "pytest", "-q", "ai/tests"]
