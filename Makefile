PYTHON ?= python

.PHONY: audit api frontend build test
audit:
	$(PYTHON) -m src.data

api:
	$(PYTHON) -m uvicorn app.main:app --host 127.0.0.1 --port 8000

frontend:
	npm --prefix frontend run dev -- --host 127.0.0.1

build:
	npm --prefix frontend run build

test:
	$(PYTHON) -m pytest -q
	npm --prefix frontend test
