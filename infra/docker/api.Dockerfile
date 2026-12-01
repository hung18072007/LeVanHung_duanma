# Multi-stage Dockerfile cho VYRO API & Workers (Modular Monolith)
FROM python:3.12-slim AS builder

WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*
COPY apps/api/pyproject.toml .
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

# Cài đặt FFmpeg và libmagic cho Media Worker, tạo user non-root (UID 10001)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg libmagic1 curl && \
    rm -rf /var/lib/apt/lists/* && \
    groupadd -g 10001 vyro && \
    useradd -u 10001 -g vyro -m -s /bin/bash vyro

WORKDIR /app
COPY --from=builder /install /usr/local
COPY apps/api/alembic.ini /app/alembic.ini
COPY apps/api/alembic /app/alembic
COPY apps/api/src /app/src

RUN chown -R vyro:vyro /app
USER vyro

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
