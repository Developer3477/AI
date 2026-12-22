PYTHON ?= python3
VENV ?= .venv
VENV_PYTHON = $(VENV)/bin/python
DEPS_MARKER = $(VENV)/.gateway-deps-installed
TEST_DEPS_MARKER = $(VENV)/.gateway-test-deps-installed

.PHONY: start test init install install-test

install: $(DEPS_MARKER)

$(DEPS_MARKER): apps/api/gateway/requirements.txt
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --disable-pip-version-check -r apps/api/gateway/requirements.txt
	touch $(DEPS_MARKER)

install-test: install $(TEST_DEPS_MARKER)

$(TEST_DEPS_MARKER): apps/api/gateway/requirements-test.txt $(DEPS_MARKER)
	$(VENV)/bin/pip install --disable-pip-version-check -r apps/api/gateway/requirements-test.txt
	touch $(TEST_DEPS_MARKER)

start: install
	$(VENV_PYTHON) -m apps.api.gateway.server

test: install
	$(VENV_PYTHON) -m unittest discover -s tests -v

init: install
	$(VENV_PYTHON) -m apps.api.gateway.cli init --db ./state/gateway.sqlite3
