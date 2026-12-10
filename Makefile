PY      ?= .venv/bin/python
UV      ?= uv
CONFIG  ?= configs/default.yaml

.PHONY: setup test lint typecheck check data run report all clean

setup:          ## create the venv and install pinned dependencies
	$(UV) venv --python 3.11 .venv
	$(UV) pip install --python $(PY) -r requirements.lock
	$(UV) pip install --python $(PY) --no-deps -e .

test:           ## unit tests (tiny synthetic fixtures, no downloads)
	$(PY) -m pytest

lint:           ## ruff
	$(PY) -m ruff check src tests
	$(PY) -m ruff format --check src tests

typecheck:      ## mypy (strict)
	$(PY) -m mypy

check: lint typecheck test

data:           ## download and build datasets (resumable)
	$(PY) -m vibench prepare --config $(CONFIG)

run:            ## run the benchmark (resumable)
	$(PY) -m vibench run --config $(CONFIG)

report:         ## summaries, charts, audio samples and outputs/report.md
	$(PY) -m vibench report --config $(CONFIG)

all: data run report

clean:          ## remove generated outputs (keeps downloaded data)
	rm -rf outputs
