ifeq ($(OS),Windows_NT)
	PYTHON := python
else
	PYTHON ?= python3
endif

export PYTHONPATH := src

.PHONY: install install-ocr test samples extract

install:
	$(PYTHON) -m pip install -r requirements.txt

install-ocr:
	$(PYTHON) -m pip install -r requirements-ocr.txt

extract:
	$(if $(FILE),,$(error Usage: make extract FILE=<path>))
	@$(PYTHON) -m change_order.cli "$(FILE)"

test:
	$(PYTHON) -m pytest -v

samples:
	$(PYTHON) scripts/generate_sample_pdf.py
	$(PYTHON) scripts/run_samples.py