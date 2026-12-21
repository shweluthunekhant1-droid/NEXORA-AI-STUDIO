FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NEXORA_DATA_DIR=/data \
    PORT=8000 \
    NEXORA_REQUIRE_AUTH=true \
    NEXORA_COOKIE_SECURE=true

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ffmpeg fontconfig fonts-dejavu-core fonts-noto-core fonts-noto-cjk \
       imagemagick sox \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN useradd --create-home --uid 10001 nexora \
    && mkdir -p /data/projects /data/assets /data/exports \
    && chown -R nexora:nexora /app /data

USER nexora

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.entrypoint:app --host 0.0.0.0 --port ${PORT:-8000}"]
