FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/agent_flow

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY migrations ./migrations
COPY agent_flow ./agent_flow
COPY deploy/docker/wait_for_services.py ./deploy/docker/wait_for_services.py

RUN addgroup --system agentflow \
    && adduser --system --ingroup agentflow --home /app agentflow \
    && mkdir -p /app/data/uploads \
    && chown -R agentflow:agentflow /app

USER agentflow
EXPOSE 8000

CMD ["sh", "-c", "python deploy/docker/wait_for_services.py && alembic upgrade head && uvicorn api.app:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
