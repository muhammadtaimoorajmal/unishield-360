# syntax=docker/dockerfile:1
#
# UniShield 360 API image. Build from the repository root:
#
#   docker build -f backend/Dockerfile -t unishield-backend .
#
# The image contains the API, its pinned dependencies and the verified detector
# model. Data (SQLite database if used, evidence images) lives in /data.

ARG PYTHON_VERSION=3.13

FROM python:${PYTHON_VERSION}-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

# ---------------------------------------------------------------- dependencies
FROM base AS builder
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /build
# Every dependency is pinned and hash-checked.
COPY backend/requirements.lock .
RUN pip install --require-hashes -r requirements.lock
COPY backend/pyproject.toml backend/README.md ./
COPY backend/app ./app
RUN pip install --no-deps . && python -m compileall -q /opt/venv/lib

# ---------------------------------------------------------------- model weights
FROM base AS weights
WORKDIR /w
COPY scripts/download_weights.py scripts/
# Downloads from the project's GitHub release and verifies the SHA-256 checksum.
RUN python scripts/download_weights.py

# ---------------------------------------------------------------- runtime
FROM base AS runtime
ARG VERSION=dev
LABEL org.opencontainers.image.title="UniShield 360 API" \
      org.opencontainers.image.description="Campus compliance monitoring, attendance and exam eligibility API" \
      org.opencontainers.image.source="https://github.com/muhammadtaimoorajmal/unishield-360" \
      org.opencontainers.image.licenses="AGPL-3.0-only" \
      org.opencontainers.image.version="${VERSION}"

RUN groupadd --system --gid 10001 unishield \
 && useradd --system --uid 10001 --gid unishield --home-dir /home/unishield --create-home unishield \
 && mkdir -p /data/media \
 && chown -R unishield:unishield /data

COPY --from=builder /opt/venv /opt/venv
COPY --from=weights /w/ml/weights/unishield-yolov8n.onnx /opt/unishield/models/unishield-yolov8n.onnx

ENV PATH=/opt/venv/bin:$PATH \
    UNISHIELD_MODEL_PATH=/opt/unishield/models/unishield-yolov8n.onnx \
    UNISHIELD_MEDIA_DIR=/data/media \
    UNISHIELD_DATABASE_URL=sqlite:////data/unishield.db \
    UNISHIELD_CAMERA_ENABLED=false \
    UNISHIELD_LOG_JSON=true \
    FORWARDED_ALLOW_IPS=127.0.0.1

USER unishield
WORKDIR /home/unishield
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=4)"]

# One worker: the video pipeline runs inside the API process and owns the camera.
# Behind a reverse proxy, set FORWARDED_ALLOW_IPS to the proxy's address (or "*" on
# a private network) so client IP addresses, used by sign-in rate limiting, are real.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]
