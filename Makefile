PY ?= .venv/bin/python
PIP ?= .venv/bin/pip
PYTHON ?= python3

.PHONY: init dev check test seed migrate clean

init:
	$(PYTHON) -m venv .venv
	$(PIP) install -r requirements.txt
	$(PY) manage.py migrate
	$(PY) manage.py seed
	@echo "\n✓ Template prêt : make dev puis http://127.0.0.1:8000/"

dev:
	$(PY) manage.py runserver

migrate:
	$(PY) manage.py makemigrations
	$(PY) manage.py migrate

seed:
	$(PY) manage.py migrate
	$(PY) manage.py seed

check:
	$(PY) manage.py check
	$(PY) manage.py test

test:
	$(PY) manage.py test

clean:
	rm -rf db.sqlite3 staticfiles
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
