PY ?= .venv/bin/python

setup:
	python3.11 -m venv .venv
	$(PY) -m pip install -r requirements.txt

run:
	$(PY) -m land_change_pipeline --config config.yaml

test:
	$(PY) -m pytest -q

.PHONY: setup run test
