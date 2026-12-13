# voice-isolation-bench-poc

**Should you put noise or voice isolation in front of your voice agent, and where? Measure it on real call recordings, then rehearse the same trade-offs on a live call.**

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![TypeScript and React](https://img.shields.io/badge/TypeScript-React-3178C6?logo=typescript&logoColor=white)](web/)
[![Checked with mypy strict](https://img.shields.io/badge/mypy-strict-2A6DB2)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2EA44F)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-santoshshin-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/santoshshin)

![A recording of the workspace: the saved benchmark opens with its recommendation and key metrics, the listening comparison marks bystander words, then a $0 demo call plays on the Raw route with leaked TV words and false barge-ins counted turn by turn.](docs/assets/live-test-bench-demo.gif)

*Recorded from the running app. Full walkthrough (about two minutes, no sound): [docs/assets/e2e-walkthrough.mp4](docs/assets/e2e-walkthrough.mp4)*

[Problem](#the-problem) · [Two capabilities](#two-complementary-capabilities) · [Key findings](#verified-key-findings) · [Architecture](#architecture) · [Budget](#estimated-budget-and-credits) · [Quick start](#quick-start-0-no-keys) · [Live test bench](#live-test-bench) · [Testing](#testing) · [Docs](#documentation)

## The problem

A voice isolation service promises cleaner audio for a voice agent. It costs money, and it can also make things worse.

- **Background voices break the basics.** A TV or a second speaker adds words to the transcript and triggers false barge-ins that cut the agent off.
- **Isolation has its own cost.** A filter can clip the first word of a short answer ("yes", "no") or add artifacts that cost words.
- **Where the filter sits matters as much as which filter you buy.** The split path sends cleaned audio to voice detection and the original audio to speech to text, so the agent stops being interrupted without losing words.

This project measures all of it on your own recordings first, then lets you hear and see it on a live call, before you pay for anything.

## Two complementary capabilities

Both run from one local workspace (React app plus a small Python API).

### 1. Offline voice-isolation benchmark and picker

Scores the same audio through **Raw**, **RNNoise**, **DeepFilterNet3**, **noisereduce** and **Krisp** (published output, live Cloud API or local VIVA) with one speech to text engine, so only the isolation step changes. It reports:

- word error rate (WER), false barge-ins and bystander words per minute
- turn-start delay, missed speech, DNSMOS, STOI, SI-SDR and real-time factor
- an 8 kHz narrowband (phone) check, cost estimates, compliance and failover readiness
- three placements per option: isolate then VAD, VAD then isolate, and the **split path**

The picker then recommends an option and a placement for your own recordings and exports ready-to-use pipeline files.

![Four layers of the offline benchmark: real-world call inputs, isolation and split-path routing, measurement and readiness, and the decision workspace with saved run artifacts.](docs/assets/offline-benchmark-architecture.png)

### 2. Live voice-agent test bench

Talk to a voice agent from the browser over WebRTC, or call a Twilio number. Browser calls switch between three routes on one Pipecat pipeline; a route only changes what each step hears.

| Route | Voice detection hears | Speech to text hears |
|---|---|---|
| **Raw audio** | Original audio | Original audio |
| **Krisp isolation** | Krisp Cloud or local VIVA output | Krisp output |
| **Krisp split path** | Krisp output | Original audio |

The inbound phone line answers with Krisp isolation (Twilio 8 kHz audio, signed webhooks, press-1 consent). Every call ends with structured notes: summary, action items and a Markdown download. **Only finalized text turns are stored, in a local SQLite database; no call audio is written to disk.**

With no keys at all, **Live test** still offers a **$0 demo call**: a scripted intake call with a TV in the room, replayed on the route you pick through the same call store and notes path as a real call. Its events illustrate what the benchmark measures; they are not measurements.

![Four layers of the live test bench: caller entry with a browser mic and an inbound phone, the live route switch, the shared real-time voice pipeline, and zero-audio call records and notes.](docs/assets/live-test-bench-architecture.png)

## Verified key findings

Measured on a small public subset (24 utterances per controlled condition, 20 Krisp recordings per scenario, 18 recordings in the placement test) with faster-whisper `base.en`. Differences of a point or two of WER may be noise. Tables, charts and limits: [outputs/report.md](outputs/report.md) and [the full reference](docs/benchmark-reference.md#results-summary).

| Finding | Evidence |
|---|---|
| Isolation helps on noisy real recordings | Over 60 real recordings, WER fell from 24.8% (raw) to 12.2% (live Krisp API) and 13.6% (Krisp published output). DeepFilterNet3 reached 22.4%; RNNoise stayed at 24.8%. |
| Isolation can hurt on clean phone calls | On phone calls raw audio had the lowest WER (7.9%); RNNoise raised it to 27.6%. |
| A second speaker defeats every suppressor | At every second-speaker level (10, 5 and 0 dB), every suppressor, including live Krisp, scored worse than raw. |
| Placement beats product choice | With live Krisp, VAD on isolated audio cut false barge-ins from 3.58 to 0.16 per minute. The split path also had the lowest WER (11.8% against 28.6% raw). |
| The split path suits phone audio | On 6 phone recordings raw had 12.13 false barge-ins per minute; the split path had 0.00 and 6.0% WER (raw 6.7%). |
| Chunked streaming adds clicks | Restarting a local model every 200 ms raised the edge-jump score from 0.98 to 2.47 (RNNoise) and 0.96 to 2.87 (DeepFilterNet3). One second of warm-up audio brought them back to 1.12 and 1.06. |
| Speech to text invents words on silence | Without a VAD filter, Whisper wrote invented words (for example "you" on digital silence) for every option except noisereduce. |

## Architecture

Python 3.11 package `vibench` (strict typing, injected components, registries instead of `if` chains) plus a React workspace. The import graph is a checked DAG: `tests/test_import_layers.py` fails on any module or package cycle, and on the picker importing the app or the report.

```text
Delivery     cli  ·  app (JSON API + static host)  ·  report  ·  enterprise_checks
                         │                │
Orchestration   picker (engine, scoring, service)  ·  pipeline  ·  factory  ·  stream_scorer
                         │
Components   datasets · enhancers · transcribe · metrics · agent (VAD, barge-in) · streaming
                         │
Contracts    audio · registry · placement · config · picker_config · krisp_protocol · results

Live path    app ──> calls (SQLite notes, $0 demo call)  ·  live_agent ──> examples/live_agent (Pipecat worker)
```

- Each component type is a small `Protocol` with a registry; one contract test runs every enhancer through the same checks.
- Runs are resumable and processed audio is cached in `data/cache/`, so the placement and streaming checks cost no extra API time.
- Deeper detail (what is measured, the audio sets, how to extend, the picker, exports, results and limits): [docs/benchmark-reference.md](docs/benchmark-reference.md).

## Estimated budget and credits

All figures are **estimates** from list prices in `configs/default.yaml` and a provider's public pricing. Check current pricing before you rely on them.

| What you run | Who bills | Estimated cost |
|---|---|---|
| Saved benchmark, picker on your recordings with cached or published Krisp output, $0 demo call, every test | nobody | $0 |
| One full benchmark pass with live Krisp (about 1.5 hours of audio) | Krisp | about $0.27 at the $0.18 per hour list price |
| Live Krisp on your own recordings | Krisp | about $0.18 per hour of audio |
| A 5 minute browser call with Krisp isolation | Krisp, OpenAI | about $0.02 of Krisp time, plus OpenAI usage (metered per call) |
| Inbound phone calls | Twilio, OpenAI, Krisp | metered by each provider |

`VIBENCH_KRISP_OFFLINE=1` makes the Krisp option replay cached output only, so a demo or test never calls the paid API.

## Quick start ($0, no keys)

Requirements: macOS or Linux, Python 3.11 (`uv` can install it), [uv](https://github.com/astral-sh/uv), Node.js 20 or newer, GNU Make, and about 2 GB of disk (more after `make data`). On Linux, `make setup` installs the CPU-only PyTorch wheels.

```bash
make setup      # create .venv, install pinned dependencies, copy .env.example to .env
make app        # build the web app, then serve http://127.0.0.1:7861
```

Open http://127.0.0.1:7861, open the saved benchmark, then open **Live test** and select **Play demo call**. Use `make app PORT=7870` for another port.

**Saved demo with no Python process:**

```bash
cd web && npm install && npm run build:static && npm run preview   # http://127.0.0.1:4173
```

The static build replays the saved benchmark from `web/public/demo`; Live test and Calls need the local API, so they are hidden there.

**Run the full benchmark** (resumable; settings live in `configs/default.yaml`):

```bash
make data       # download and build both audio sets
make bench      # run the benchmark
make enterprise # network probe, 8 kHz narrowband check, failover drill
make report     # summaries, charts and outputs/report.md
make pick INPUT=my_calls BUDGET=100 SCENARIO=phone   # picker on your own recordings
make help       # every target
```

## Live test bench

Put keys in `.env` (copied from [.env.example](.env.example)). `vibench` loads it at startup; a variable already set in your shell wins. `.env` is git-ignored and the loader logs names only, never values.

| Variable | Unlocks |
|---|---|
| none | Saved benchmark, picker, cached or published Krisp output, $0 demo call |
| `KRISP_API_KEY` | Live Krisp arm in the benchmark and picker; Krisp isolation and split routes on live calls |
| `KRISP_VIVA_API_KEY`, `KRISP_VIVA_FILTER_MODEL_PATH`, optional `KRISP_VIVA_TURN_MODEL_PATH` | Local Krisp VIVA SDK instead of Krisp Cloud (`VIBENCH_KRISP_BACKEND=auto`, `cloud` or `viva`) |
| `OPENAI_API_KEY` (model overrides in `.env.example`) | Live calls: speech to text, replies, speech and post-call notes |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `PHONE_PUBLIC_URL` | Inbound phone calls with signed webhooks and press-1 consent |
| `VIBENCH_CALLS_DB` | Another path for the call database (use the same value for every process) |
| `VIBENCH_KRISP_OFFLINE=1` | Krisp option replays cached output only |

**Browser call:**

```bash
make live-agent-setup        # Pipecat runtime in an isolated environment (.cache/live-agent)
make app                     # terminal 1: the workspace
make live-agent MODE=split   # terminal 2: MODE is raw, isolated or split (one terminal per mode)
```

Open **Live test**, choose the route, select **Start call**, allow the microphone, talk, end the call and review the notes in **Calls**. Without a Krisp key use `MODE=raw`.

**Phone call:** `make phone` starts the inbound Twilio runner on port 7866. It needs a public HTTPS origin that forwards to it. Setup and consent flow: [docs/phone-agent.md](docs/phone-agent.md). Full live steps and the paid end-to-end check: [docs/live-agent.md](docs/live-agent.md).

## Testing

Tests use synthetic fixtures and never call a paid API.

| Check | Command |
|---|---|
| Everything a change must pass (ruff lint, ruff format, mypy strict, pytest) | `make check` |
| Unit and integration tests only | `make test` |
| Import layers (no cycles, picker stays below app and report) | `.venv/bin/python -m pytest tests/test_import_layers.py` |
| HTTP end to end: the real server on a real loopback socket (health, catalog, saved runs, audio, report download, raw, isolated and split demo calls with notes, cross-site 403, no audio files written) | `.venv/bin/python -m pytest tests/test_http_e2e.py` |
| Real Whisper and Silero models on local data (slower) | `make test-e2e` |
| Frontend: unit tests, static build, production build | `cd web && npm test && npm run build:static && npm run build` |
| Live worker, offline (after `make live-agent-setup`) | see below |

```bash
for t in test_browser test_phone test_krisp_cloud; do
  PYTHONPATH=src .cache/live-agent/bin/python -m unittest examples.live_agent.$t
done
```

Run `npm run build` last, because `make app` serves `web/dist`.

## Repository layout

```text
configs/                       benchmark and picker settings (default.yaml)
src/vibench/                   benchmark, picker, enhancers, metrics, report builders
src/vibench/app/web/           JSON API and static host (Starlette)
src/vibench/calls/             call records, structured notes, Markdown export, $0 demo call
examples/live_agent/           Pipecat worker for browser and phone calls, with offline tests
web/                           React workspace (Vite, Tailwind); saved demo in web/public/demo
docs/                          guides, reference and assets
outputs/                       committed summaries, charts and report from the reference run
tests/                         pytest suite, including the HTTP end-to-end test
```

## Documentation

- [Benchmark and picker reference](docs/benchmark-reference.md): what is compared and measured, audio sets, extending, picker, exports, results, limits
- [Live voice agent](docs/live-agent.md): $0 demo call, browser calls, Krisp Cloud and local VIVA, verification
- [Inbound phone agent](docs/phone-agent.md): Twilio setup, consent, call notes
- [Commercial isolation APIs](docs/commercial-apis.md): adding other cloud enhancers
- [Data licenses](DATA_LICENSES.md): third-party data and models

## License and data

Code: MIT ([LICENSE](LICENSE)). **The Krisp Voice Isolation Benchmark Dataset and Krisp's processed outputs are CC BY-NC 4.0 (non-commercial).** They are downloaded to your machine by `make data` and are not included in or redistributed by this repository. Please keep any use of them non-commercial and credit Krisp Technologies, Inc.

## Support

If this project helped you, you can [buy me a coffee](https://buymeacoffee.com/santoshshin).
