UV ?= uv
PYTHON ?= $(UV) run --locked --extra dev python
RUFF ?= $(UV) run --locked --extra dev ruff

.PHONY: sync check lint format format-check test docs-check knowledge-check size-check package ubs-check

sync:
	$(UV) sync --locked --extra dev

check: lint format-check size-check test docs-check knowledge-check package ubs-check

lint:
	$(RUFF) check src scripts tests contracts upstream/ambient

format:
	$(RUFF) format src scripts tests contracts upstream/ambient

format-check:
	$(RUFF) format --check src scripts tests contracts upstream/ambient

size-check:
	$(PYTHON) scripts/check_size.py
	$(PYTHON) scripts/check_size.py --root upstream/ambient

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

ubs-check:
	$(PYTHON) scripts/check_ubs.py
