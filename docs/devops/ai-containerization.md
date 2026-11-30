
# AI Containerization — OPS-04

## Overview

The DocFlow AI extraction pipeline has been containerized
using Python 3.11 and Tesseract OCR.

## Docker Image

- Dockerfile: ai/Dockerfile
- Image: docflow-ai-ocr:test
- Base image: python:3.11-slim
- OCR engine: Tesseract 5.5.0 (observed locally)

## Build

docker build -f ai/Dockerfile -t docflow-ai-ocr:test .

## Run Offline Tests

docker run --rm --network none \
  -e DOCFLOW_ENABLE_LLM=0 \
  docflow-ai-ocr:test

## Docker Compose

The ai-tests service is available under the testing profile.

docker compose --profile testing run --rm ai-tests

## Current Test Results

- Passed: 650
- Failed: 2
- Skipped: 3
- Outbound network attempts: 0

## Known Failure

Document: po_scanned_05

Expected item description:
Power Adapter

Actual item description:
Power Adapter.

The punctuation difference causes one dataset assertion
to fail and reduces fully correct documents from 15 to 14.

The issue is reproducible inside Docker.
Its cause has not yet been isolated to OCR or text postprocessing.

## Next Actions

- Coordinate with the AI engineer.
- Investigate OCR and text normalization.
- Re-run all AI tests inside Docker.
- Add AI testing to CI without hiding failures.
- Integrate backend and frontend services when available.

## Safety

- Never bake API credentials into Docker images.
- Keep live Gemini calls disabled during ordinary tests.
- Never change ground-truth data merely to pass CI.
