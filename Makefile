PYTHON ?= python
RUFF ?= ruff

.PHONY: check lint format format-check test docs-check knowledge-check size-check

check: lint format-check size-check test docs-check knowledge-check

lint:
	$(RUFF) check src scripts tests

format:
	$(RUFF) format src scripts tests

format-check:
	$(RUFF) format --check src scripts tests

size-check:
	$(PYTHON) scripts/check_size.py

test:
	$(PYTHON) -m unittest discover -s tests -v

docs-check:
	$(PYTHON) scripts/check_docs.py

knowledge-check:
	$(PYTHON) scripts/check_knowledge.py --check
