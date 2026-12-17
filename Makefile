PYTHON ?= python3

.PHONY: start test init
start:
	$(PYTHON) -m apps.api.gateway.server

test:
	$(PYTHON) -m unittest discover -s tests -v

init:
	$(PYTHON) -m apps.api.gateway.cli init --db ./state/gateway.sqlite3
