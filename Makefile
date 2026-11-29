UV ?= uv
PYTHON ?= $(UV) run --locked --extra dev python
RUFF ?= $(UV) run --locked --extra dev ruff
RUNTIME_ENV ?= .venv-runtime
RUNTIME_PYTHON = $(RUNTIME_ENV)/bin/python
MOCK_ENV = env AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1 AWS_EC2_METADATA_DISABLED=true AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_ENDPOINT_URL=http://127.0.0.1:9 OTEL_SDK_DISABLED=true

.PHONY: sync setup tk-setup check verify runtime-check frontend-check contract-check lint format format-check test docs-check knowledge-check size-check architecture-check package ubs-check

sync:
	$(UV) sync --locked --extra dev

setup: sync
	$(UV) run --locked --extra dev pre-commit install --install-hooks

tk-setup: sync
	@set -eu; tmp=$$(mktemp); trap 'rm -f "$$tmp"' EXIT; \
	  curl --fail --silent --show-error --location \
	    https://raw.githubusercontent.com/wedow/ticket/266b9d38d5090f1af4e5184afd21b183b3bbe878/ticket -o "$$tmp"; \
	  printf '%s  %s\n' 408f2c113ecc3bc071507593a78386f1b4cc743be6491c9e9f2627efd4d9902b "$$tmp" | sha256sum --check --status; \
	  install -m 0755 "$$tmp" .venv/bin/tk

check: lint format-check size-check architecture-check test docs-check knowledge-check package ubs-check

verify: check runtime-check frontend-check

lint:
	$(RUFF) check src scripts tests checks infrastructure agent contracts

format:
	$(RUFF) format src scripts tests checks infrastructure agent contracts

format-check:
	$(RUFF) format --check src scripts tests checks infrastructure agent contracts

size-check:
	$(PYTHON) scripts/check_size.py

architecture-check:
	$(PYTHON) scripts/check_architecture.py

test:
	$(PYTHON) -m unittest discover -s tests -v

docs-check:
	@if [ -n "$${BASE:-}" ]; then \
	  $(PYTHON) scripts/check_docs.py --base "$$BASE" --head "$$HEAD"; \
	else \
	  $(PYTHON) scripts/check_docs.py; \
	fi

knowledge-check:
	$(PYTHON) scripts/check_knowledge.py --check

package:
	$(UV) build --offline --no-sources
	$(PYTHON) scripts/check_package.py

ubs-check:
	$(PYTHON) scripts/check_ubs.py

# Separate processes prevent fixture-level SDK doubles from crossing suite boundaries.
runtime-check:
	UV_PROJECT_ENVIRONMENT=$(RUNTIME_ENV) $(UV) sync --locked --extra dev --extra platform --extra infrastructure --extra agent --no-editable --reinstall-package ambient-engineering-cell
	mkdir -p dist/verification
	$(MOCK_ENV) $(RUNTIME_PYTHON) -m pytest checks/platform --import-mode=importlib --cov=ambient_cell --cov=infrastructure --cov=agent --cov-branch --cov-report=term-missing --cov-report=json:dist/verification/domain-coverage.json --junitxml=dist/verification/platform.xml
	$(MOCK_ENV) $(RUNTIME_PYTHON) -m pytest checks/infrastructure --import-mode=importlib --cov=ambient_cell --cov=infrastructure --cov=agent --cov-append --cov-branch --cov-report= --junitxml=dist/verification/infrastructure.xml
	$(MOCK_ENV) $(RUNTIME_PYTHON) -m pytest checks/agent --import-mode=importlib --cov=ambient_cell --cov=infrastructure --cov=agent --cov-append --cov-branch --cov-report=json:dist/verification/runtime-coverage.json --junitxml=dist/verification/agent.xml
	$(RUNTIME_PYTHON) -m coverage report --include="*/ambient_cell/domain/*,*/ambient_cell/platform/job_execution/worker.py" --fail-under=85
	$(RUNTIME_PYTHON) scripts/check_coverage.py
	$(RUNTIME_PYTHON) scripts/check_runtime_entrypoints.py

frontend-check:
	cd frontend && npm ci && npm audit --audit-level=moderate && npm run format:check && npm run lint && npm run build
	cd contracts/browser && npm ci && npm test

# Requires a ready local Floci service; this target never starts or contacts AWS.
contract-check:
	$(RUNTIME_PYTHON) -m pytest contracts/ambient --import-mode=importlib --junitxml=dist/verification/floci.xml

# Same publication contract on both CI providers.
docs-site:
	$(PYTHON) scripts/build_docs_site.py
	$(UV) run --locked --extra docs zensical build --clean
	$(PYTHON) scripts/build_docs_site.py --check
