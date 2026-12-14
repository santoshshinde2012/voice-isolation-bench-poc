# voice-isolation-bench-poc: common tasks. Run `make help` for the list.
PY      ?= .venv/bin/python
UV      ?= uv
CONFIG  ?= configs/default.yaml
PORT    ?= 7861
MODE    ?= raw
LIVE_PY ?= .cache/live-agent/bin/python
DOCS_PORT ?= 8010
INPUT   ?= data/picker_demo/mixed
BUDGET  ?= 100
SCENARIO ?= any
# Linux: install the CPU-only PyTorch wheels (the default PyPI wheels pull about 4 GB of CUDA).
TORCH_INDEX ?= $(if $(filter Linux,$(shell uname -s)),--index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cpu)
# keep a Mac awake during long runs when caffeinate exists
CAFFEINATE := $(shell command -v caffeinate >/dev/null 2>&1 && echo caffeinate -i)

.DEFAULT_GOAL := help
.PHONY: docs docs-serve
.PHONY: help setup lint format typecheck test test-e2e check data bench enterprise report all web-build app live-agent-setup live-agent phone pick clean

help:           ## list targets
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

setup:          ## create the venv and install pinned dependencies
	$(UV) venv --python 3.11 .venv
	$(UV) pip install --python $(PY) $(TORCH_INDEX) -r requirements.lock
	$(UV) pip install --python $(PY) --no-deps -e .
	@test -f .env || cp .env.example .env

lint:           ## ruff lint and format check
	$(PY) -m ruff check src tests
	$(PY) -m ruff format --check src tests

format:         ## apply ruff formatting and safe fixes
	$(PY) -m ruff format src tests
	$(PY) -m ruff check --fix src tests

typecheck:      ## mypy (strict)
	$(PY) -m mypy

test:           ## unit and integration tests (synthetic fixtures, no network)
	$(PY) -m pytest -q

test-e2e:       ## also run the real Whisper and Silero models on local data
	VIBENCH_E2E=1 $(PY) -m pytest -q

check: lint typecheck test   ## Python lint, format, type checks and tests

docs:           ## validate Markdown and build the searchable site in .cache/docs
	$(UV) run --script tools/docs.py

docs-serve: docs ## preview documentation on loopback (DOCS_PORT=8010)
	$(UV) run --no-project --python 3.11 python -m http.server $(DOCS_PORT) --bind 127.0.0.1 --directory .cache/docs

data:           ## download and build datasets (resumable)
	$(PY) -m vibench prepare --config $(CONFIG)

bench:          ## run the benchmark (resumable; live Krisp API only when KRISP_API_KEY is set)
	$(CAFFEINATE) $(PY) -m vibench run --config $(CONFIG)

enterprise:     ## network probe, 8 kHz narrowband check, failover drill (no paid API time)
	$(CAFFEINATE) $(PY) -m vibench enterprise --config $(CONFIG)

report:         ## summaries, charts, audio samples and outputs/report.md
	$(PY) -m vibench report --config $(CONFIG)

all: data bench enterprise report   ## data, benchmark, enterprise checks and report

web-build:      ## install frontend deps and build the static app into web/dist
	cd web && npm install && npm run build

app: web-build  ## start the picker web app on http://127.0.0.1:$(PORT)
	$(PY) -m vibench app --config $(CONFIG) --port $(PORT)

live-agent-setup: ## install the optional live Pipecat runtime in an isolated environment
	@test -x "$(LIVE_PY)" || $(UV) venv --python 3.11 .cache/live-agent
	$(UV) pip install --python $(LIVE_PY) -r examples/live_agent/requirements.txt

live-agent:     ## run a local WebRTC agent (MODE=raw, isolated, or split)
	@agent_port=$$(PYTHONPATH=src $(LIVE_PY) -m vibench.live_agent "$(MODE)") && \
	VIBENCH_AGENT_MODE="$(MODE)" PYTHONPATH=src $(LIVE_PY) -m examples.live_agent.bot \
		--transport webrtc --host 127.0.0.1 --port "$$agent_port" \
		--allowed-origins "http://127.0.0.1:$$agent_port"

phone:          ## receive inbound Twilio calls on the phone runner at port 7866
	PYTHONPATH=src $(LIVE_PY) -m examples.live_agent.phone

pick:           ## pick from the CLI: make pick INPUT=my_calls BUDGET=100 SCENARIO=phone
	$(PY) -m vibench pick --config $(CONFIG) --input $(INPUT) --budget-ms $(BUDGET) --scenario $(SCENARIO)

clean:          ## remove picker runs and tool caches (keeps data, .env and benchmark results)
	rm -rf outputs/picker/runs .pytest_cache .mypy_cache .ruff_cache
