# One image holds the API and the interface it serves. Build it from the root of the repository:
#   docker build -f backend/Dockerfile -t mip .

# --- the interface: `npm run build` (type check and vite); only the result goes into the image
FROM node:22-alpine AS interface
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- the API, with the interface
FROM python:3.12-slim-bookworm
# upgrade: the base image is rebuilt only now and then, so security fixes of Debian that came later are taken here (the scan in CI)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && apt-get install -y --no-install-recommends git=1:2.39.* && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-postgres.txt ./
RUN pip install --no-cache-dir -r requirements-postgres.txt
COPY backend/ ./
COPY samples/ /app/samples/
COPY --from=interface /app/dist /app/static
RUN useradd -m mip && mkdir -p /data && chown -R mip /app /data
USER mip
# The version that is running, shown by the metric mip_build_info (set it with --build-arg MIP_VERSION=1.2.3).
ARG MIP_VERSION=dev
ENV MIP_VERSION=$MIP_VERSION
# Runs with a read-only root file system: everything it writes (clones, git, temporary files) goes to /data and /tmp,
# which the platform mounts as writable volumes. A shared deployment has no demo data and no local directories to read,
# and logs one JSON object per line, which is what the platform's log collector (Fluent Bit) parses.
ENV MIP_WORKDIR=/data/work \
    HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    MIP_STATIC_DIR=/app/static \
    MIP_LOG_FORMAT=json \
    MIP_METRICS_PORT=9090 \
    MIP_ENABLE_DEMO=false \
    MIP_ALLOW_LOCAL_PATHS=false
# 8080: the API and the interface (behind the load balancer; the port of every service of the platform).
# 9090: the Prometheus metrics, only for the collector (not behind the load balancer).
EXPOSE 8080 9090
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2)"
CMD ["uvicorn", "mip.main:app", "--host", "0.0.0.0", "--port", "8080"]
