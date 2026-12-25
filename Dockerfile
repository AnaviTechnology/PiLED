# syntax=docker/dockerfile:1

FROM node:20-alpine AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim-bookworm AS deps
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc python3-dev linux-libc-dev \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY pyproject.toml README.md ./
COPY backend ./backend
RUN pip install --no-cache-dir --prefix=/install ".[hardware]"

FROM python:3.13-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 \
    PILED_DATA_DIR=/data \
    PILED_HOST=0.0.0.0 \
    PILED_PORT=8080 \
    PILED_STATIC_DIR=/app/static
COPY --from=deps /install /usr/local
COPY --from=frontend-build /build/dist /app/static
RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8080 80
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3).status == 200 else 1)"
ENTRYPOINT ["python", "-m", "piled"]
