PYTHON ?= python3
SRC := src/screensense

.PHONY: help install lint format typecheck test check clean

help:
	@echo "Available targets: install lint format typecheck test check clean"

install:
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	$(PYTHON) -m ruff check $(SRC) tests

format:
	$(PYTHON) -m ruff format $(SRC) tests

typecheck:
	$(PYTHON) -m mypy $(SRC)

test:
	$(PYTHON) -m pytest

check: lint typecheck test

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -rf .pytest_cache .mypy_cache .ruff_cache build dist *.egg-info .coverage htmlcov
