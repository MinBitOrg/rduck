# One image for the web server and the jobs.
# To use an internal registry, set these two in the build arguments.
ARG NODE_IMAGE=node:24.24.0-alpine
ARG PYTHON_IMAGE=python:3.13.18-slim

FROM ${NODE_IMAGE} AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ${PYTHON_IMAGE} AS python
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.11.32
COPY requirements.txt /build/
COPY vendor/ /build/vendor/
RUN uv venv /opt/venv \
 && uv pip install --python /opt/venv --no-cache --compile-bytecode \
      --find-links /build/vendor -r /build/requirements.txt

FROM ${PYTHON_IMAGE}
# Nothing is installed when the image runs, and pip brings its own old copies of other packages.
RUN pip uninstall --yes --quiet --root-user-action=ignore pip \
 && useradd --create-home --uid 10001 rduck
COPY --from=python /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DBT_SEND_ANONYMOUS_USAGE_STATS=false \
    DBT_TARGET_PATH=/tmp/dbt/target \
    DBT_LOG_PATH=/tmp/dbt/logs \
    RDUCK_ROOT=/project \
    RDUCK_IN_CONTAINER=1
USER rduck
# DuckDB's extensions are part of the image, so nothing is downloaded when it runs.
RUN rduck install-extensions
WORKDIR /project
COPY . .
COPY --from=web /web/dist web/dist
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
