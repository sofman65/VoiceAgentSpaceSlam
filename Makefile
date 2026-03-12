PYTHON ?= python3
VENV ?= .venv
VENV_PYTHON := $(VENV)/bin/python
VENV_PIP := $(VENV)/bin/pip
NPM ?= npm

.PHONY: backend-install frontend-install backend agent frontend ingest check

$(VENV_PYTHON):
	$(PYTHON) -m venv $(VENV)

backend-install: $(VENV_PYTHON)
	$(VENV_PIP) install -r requirements.txt

frontend-install:
	cd frontend && $(NPM) ci

backend: $(VENV_PYTHON)
	$(VENV_PYTHON) -m uvicorn backend.app:app --reload --host 0.0.0.0 --port 8000

agent: $(VENV_PYTHON)
	$(VENV_PYTHON) -m backend.livekit_agent dev

frontend:
	cd frontend && $(NPM) run dev

ingest: $(VENV_PYTHON)
	$(VENV_PYTHON) -m backend.ingest --reset

check: $(VENV_PYTHON)
	$(VENV_PYTHON) -m compileall backend
	cd frontend && $(NPM) run check
