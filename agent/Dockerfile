# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
# Build from repository root: docker build -f agent/Dockerfile -t ambient-agent .
FROM python:3.11.14-bookworm@sha256:7489d7e0542e9e5548fb1b0a8689ae7dfefc10bae31c21aa11f1046a2e5bc37f
ENV UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 \
    AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 DOCKER_CONTAINER=1 \
    AMBIENT_AGENT_CONFIG=/app/agent/config.yaml
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY LICENSES ./LICENSES
RUN useradd -m -u 1000 appuser && pip install --no-cache-dir uv==0.11.33 && \
    uv sync --locked --extra agent --no-dev --no-editable
ENV PATH="/app/.venv/bin:${PATH}"
COPY --chown=appuser:appuser agent/config.yaml ./agent/config.yaml
USER appuser
EXPOSE 8080 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/ping').read()" || exit 1
CMD ["opentelemetry-instrument", "python", "-m", "ambient_cell.agent"]
