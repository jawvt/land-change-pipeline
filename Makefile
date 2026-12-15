PY ?= .venv/bin/python
BEFORE ?= examples/leeville_1990.tif
AFTER ?= examples/leeville_2025.tif

setup:
	python3.11 -m venv .venv
	$(PY) -m pip install -r requirements.txt

run:
	$(PY) -m land_change_pipeline --config config.yaml

compare:
	$(PY) -m land_change_pipeline.compare "$(BEFORE)" "$(AFTER)"

test:
	$(PY) -m pytest -q

.PHONY: setup run compare test
