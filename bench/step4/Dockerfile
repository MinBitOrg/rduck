ARG PYTHON_IMAGE=python:3.13.18-slim
FROM ${PYTHON_IMAGE}
RUN pip install --no-cache-dir --root-user-action=ignore \
      asyncpg==0.32.0 duckdb==2.0.1 fastapi==0.168.5 httptools==0.9.0 \
      "psycopg[binary]==3.3.11" uvicorn==0.58.0 uvloop==0.24.0
WORKDIR /step4
COPY extensions.py ./
RUN python extensions.py
COPY . .
