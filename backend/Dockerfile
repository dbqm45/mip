FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-postgres.txt ./
RUN pip install --no-cache-dir -r requirements-postgres.txt
COPY backend/ ./
COPY samples/ /app/samples/
RUN useradd -m mip && mkdir -p /data && chown -R mip /app /data
USER mip
ENV MIP_WORKDIR=/data/work
EXPOSE 8000
CMD ["uvicorn", "mip.main:app", "--host", "0.0.0.0", "--port", "8000"]
