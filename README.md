# voice-isolation-bench-poc

**Measure voice isolation offline on real call recordings, then rehearse the same trade-offs on a live voice agent: Raw, Krisp isolation and the split path, with text-only transcripts and structured post-call notes.**

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![TypeScript and React](https://img.shields.io/badge/TypeScript-React-3178C6?logo=typescript&logoColor=white)](web/)
[![License: MIT](https://img.shields.io/badge/License-MIT-2EA44F)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-santoshshin-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/santoshshin)

![A live recording of the workspace: the saved benchmark opens with its recommendation and key metrics, the listening comparison marks bystander words, then a $0 demo call plays on the Raw route with leaked TV words and false barge-ins counted turn by turn.](docs/assets/live-test-bench-demo.gif)

*Recorded from the running app. Full walkthrough (about two minutes, no sound): [docs/assets/e2e-walkthrough.mp4](docs/assets/e2e-walkthrough.mp4)*

[Problem](#the-problem) · [Two paths](#two-paths-one-workspace) · [Walkthrough](#end-to-end-walkthrough) · [Quick start](#quick-start-0-no-keys) · [Live providers](#live-provider-mode) · [Verify](#verify-your-checkout) · [Layout](#repository-layout) · [Reference](#reference)

## The problem

A voice isolation service promises cleaner audio for a voice agent. It costs money, and it can also make things worse.

- **Background voices break the basics.** A TV or a second speaker adds words to the transcript and triggers false barge-ins that cut the agent off.
- **Isolation has its own cost.** A filter can clip the first word of a short answer ("yes", "no") or add artifacts that cost words.
- **Where the filter sits matters as much as which filter you buy.** The split path sends cleaned audio to voice detection and the original audio to speech to text, so the agent stops being interrupted without losing words.

This project measures all of it on your own recordings first, then lets you hear and see it on a live call, before you pay for anything.

## Two paths, one workspace

### 1. Offline benchmark and picker

Scores the same audio through Raw, RNNoise, DeepFilterNet3, noisereduce and Krisp (published output, live Cloud API or local VIVA) with one speech to text engine, so only the isolation step changes. It reports word error rate, false barge-ins, bystander words, turn-start delay, DNSMOS, STOI, SI-SDR, latency, cost, compliance and failover readiness. The picker then recommends an option and a placement for your own recordings.

![Four layers of the offline benchmark: real-world call inputs, isolation and split-path routing, measurement and readiness, and the decision workspace with saved run artifacts.](docs/assets/offline-benchmark-architecture.png)

### 2. Live voice agent test bench

Talk to a voice agent from the browser over WebRTC, or call a Twilio number. Three routes share one Pipecat pipeline; a route only changes what each step hears.

| Route | Voice detection hears | Speech to text hears |
|---|---|---|
| **Raw audio** | Original audio | Original audio |
| **Krisp isolation** | Krisp Cloud or local VIVA output | Krisp output |
| **Krisp split path** | Krisp output | Original audio |

With no keys and no worker running, **Live test** still offers a **$0 demo call**: a scripted intake call with a TV in the room, replayed on the route you pick through the same call store and post-call notes path as a real call. Only finalized text turns are stored, in a local SQLite database; no call audio is written to disk.

![Four layers of the live test bench: caller entry with a browser mic and an inbound phone, the live route switch, the shared real-time voice pipeline, and zero-audio call records and notes.](docs/assets/live-test-bench-architecture.png)

## End-to-end walkthrough

Everything below runs at $0 after [Quick start](#quick-start-0-no-keys). The [walkthrough video](docs/assets/e2e-walkthrough.mp4) follows the same steps.

| Step | Screen | What you see |
|---|---|---|
| 1 | **Browse benchmarks** | The saved demo run: 18 phone recordings scored on every option and placement. |
| 2 | **Result** | The recommendation (Krisp Voice Isolation on the split path) and key metrics against raw audio: word error rate, false barge-ins, bystander words and added latency. |
| 3 | **Listen** | Original against isolated audio for each recording, with a transcript diff that marks dropped, wrong, bystander and hallucinated words. |
| 4 | **Details** | Trade-off charts, then **Evidence and limits**, **All configurations**, **Phone audio and voice detection**, **Audio routing**, **Cost estimate** and **Deployment readiness**. |
| 5 | **Downloads** | The report, summary and cost CSVs and the pipeline file. A run on your recordings adds Pipecat and LiveKit files and listening WAVs. |
| 6 | **New benchmark** | Attach your own recordings (WAV, FLAC, OGG or MP3) and run the picker on your machine, or use the sample presets after `make data`. |
| 7 | **Live test** | Pick a route. The table compares the same call on all three routes: false barge-ins, bystander words, clipped words and turn-start delay. |
| 8 | **Play demo call** | Turns arrive one by one. Words that leaked in from the TV are highlighted, false barge-ins and clipped words are tagged, and the counters update live. With a worker running, **Start call** uses your microphone instead. |
| 9 | **Calls** | The finished call opens with its summary, notes, action items and transcript. **Download notes** saves Markdown. On the Raw route the TV words leak into the notes too. |

The demo call is a fixed script that illustrates what the benchmark measures; its events are not measurements. Details: [docs/live-agent.md](docs/live-agent.md#try-it-first-with-the-0-demo-call).

## Quick start ($0, no keys)

### Prerequisites

| Tool | Version | Used for |
|---|---|---|
| Python | 3.11 | benchmark, picker and API |
| [uv](https://github.com/astral-sh/uv) | current | virtual environments (it can download Python 3.11 for you) |
| Node.js | 20 or newer | the web workspace |
| GNU Make | any | the commands below |
| Disk | about 2 GB for the app; more after `make data` | dependencies, models and audio sets |

macOS or Linux. On Linux, `make setup` installs the CPU-only PyTorch wheels.

### Run the workspace

```bash
make setup      # create .venv, install pinned dependencies, copy .env.example to .env
make app        # build the web app, then serve http://127.0.0.1:7861
```

Open http://127.0.0.1:7861, open the saved benchmark, then open **Live test** and select **Play demo call**. Use `make app PORT=7870` for another port.

### Saved demo with no Python process

```bash
cd web && npm install && npm run build:static && npm run preview   # http://127.0.0.1:4173
```

The static build replays the saved benchmark from `web/public/demo`. Live test and Calls need the local API, so they are hidden there.

### Run the full benchmark

```bash
make data       # download and build both audio sets (resumable)
make bench      # run the benchmark (resumable; rerun to continue)
make enterprise # network probe, 8 kHz narrowband check, failover drill
make report     # summaries, charts and outputs/report.md
make pick INPUT=my_calls BUDGET=100 SCENARIO=phone   # picker on your own recordings
make help       # every target
```

All settings live in `configs/default.yaml`. Outputs go to `outputs/results/` (per file, git-ignored), `outputs/summary/`, `outputs/charts/` and `outputs/report.md`.

## Live provider mode

Put keys in `.env` (copied from [.env.example](.env.example)). `vibench` loads it at startup; a variable already set in your shell wins. `.env` is git-ignored and the loader logs names only, never values.

| Variable | Unlocks | Spend |
|---|---|---|
| none | Saved benchmark, picker on your recordings, cached or published Krisp output, $0 demo call | none |
| `KRISP_API_KEY` | Live Krisp arm in the benchmark and picker; **Krisp isolation** and **Krisp split path** routes on live calls | Krisp API time (a full benchmark pass streams about 1.5 hours of audio, about $0.27 at the $0.18 per hour list price) |
| `KRISP_VIVA_API_KEY`, `KRISP_VIVA_FILTER_MODEL_PATH`, optional `KRISP_VIVA_TURN_MODEL_PATH` | Local Krisp VIVA SDK instead of Krisp Cloud on live calls (`VIBENCH_KRISP_BACKEND=auto`, `cloud` or `viva`) | Krisp SDK licence |
| `OPENAI_API_KEY` (model overrides in `.env.example`) | Live calls: speech to text, replies, speech and structured post-call notes | OpenAI usage per call |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `PHONE_PUBLIC_URL` | Inbound phone calls with signed webhooks and press-1 consent | Twilio, OpenAI and Krisp usage |
| `VIBENCH_CALLS_DB` | Another path for the call history database (set the same value for every process) | none |
| `VIBENCH_KRISP_OFFLINE=1` | Krisp option replays cached output only, so a demo or test never calls the paid API | none |

Start a browser call:

```bash
make live-agent-setup        # Pipecat runtime in an isolated environment (.cache/live-agent)
make app                     # terminal 1: the workspace
make live-agent MODE=split   # terminal 2: MODE is raw, isolated or split (one terminal per mode)
```

Open **Live test**, choose the route, select **Start call**, allow the microphone, talk, end the call and review the notes in **Calls**. Without `KRISP_API_KEY` (or VIVA), use `MODE=raw`. Full steps and the paid end-to-end check: [docs/live-agent.md](docs/live-agent.md).

Answer inbound phone calls:

```bash
make phone                   # inbound Twilio runner on port 7866
```

The runner needs a public HTTPS origin that forwards to it. Setup, consent flow and offline checks: [docs/phone-agent.md](docs/phone-agent.md).

## Verify your checkout

```bash
make check                                    # ruff check, ruff format --check, mypy (strict), pytest
cd web && npm test && npm run build:static && npm run build
```

The optional live runtime has its own offline tests (no provider calls):

```bash
make live-agent-setup
for t in test_browser test_phone test_krisp_cloud; do
  PYTHONPATH=src .cache/live-agent/bin/python -m unittest examples.live_agent.$t
done
```

Tests use synthetic fixtures and never call a paid API. Two slower tests that load models run only with `VIBENCH_E2E=1` (`make test-e2e`). Run `npm run build` last, because `make app` serves `web/dist`.

## Repository layout

```text
configs/                       benchmark and picker settings (default.yaml)
src/vibench/                   benchmark, picker, enhancers, metrics, report builders
src/vibench/app/web/           JSON API and static host (Starlette)
src/vibench/calls/             call records, structured notes, Markdown export, $0 demo call
src/vibench/live_agent.py      launcher contract for the live agent routes
src/vibench/krisp_protocol.py  Krisp handshake, errors and retries
examples/live_agent/           Pipecat worker for browser and phone calls, with offline tests
web/                           React workspace (Vite, Tailwind); saved demo in web/public/demo
docs/                          live-agent.md, phone-agent.md, commercial-apis.md, assets/
outputs/                       committed summaries, charts and report from the reference run
tests/                         pytest suite (synthetic fixtures, no network)
```

## Documentation

- [Live voice agent](docs/live-agent.md): $0 demo call, browser calls, Krisp Cloud and local VIVA, verification
- [Inbound phone agent](docs/phone-agent.md): Twilio setup, consent, call notes, offline checks
- [Commercial isolation APIs](docs/commercial-apis.md): adding other cloud enhancers
- [Data licenses](DATA_LICENSES.md): third-party data and models

## Reference

The sections below are the detailed reference for the benchmark and the picker: what is compared and measured, the audio sets, architecture, how to extend it, the picker and its diagnostics, results, limits and licenses.

## What it compares

- **Raw**: no processing (the baseline)
- **RNNoise**: Xiph's classic small recurrent denoiser
- **DeepFilterNet3**: an open real-time speech enhancement model
- **noisereduce**: spectral gating, no neural network
- **Krisp VI 2.5 (published output)**: a reference arm. No Krisp model runs for this arm. We
  score the processed files Krisp published for its own benchmark, with the same tools as
  everything else.
- **Krisp API VIVA-tel (live)**: the same audio sent through the live Krisp Voice Isolation
  API (needs your own `KRISP_API_KEY`; skipped when no key is set).

## What it measures

- **Word error rate (WER)** with faster-whisper (`base.en`, CPU). Corpus-level: all errors
  divided by all reference words.
- **Bystander words**: words the engine wrote while only a second voice (or only noise) was
  audible. The right answer there is nothing, so every word is a mistake.
- **DNSMOS P.835** (SIG, BAK, OVRL): Microsoft's reference-free quality predictor, 1 to 5.
- **STOI and SI-SDR** on our controlled mixes, where the clean speech is known.
- **Real-time factor**: processing time divided by audio length.
- **Voice agent front end** (offline): Silero VAD plus a small barge-in state machine, giving
  false triggers, misses, turn-start delay and false barge-ins. Also a check of what Whisper
  writes on near-silence.
- **Placement test**: where should the isolator sit? Every option runs in three placements
  next to a no-isolation baseline: isolate then VAD, VAD then isolate, and the **split path**
  (the VAD hears isolated audio, the STT hears raw audio). The split path costs nothing extra:
  it reuses the isolated audio that is already cached.
- **Streaming check**: frameworks feed a denoiser small chunks, not whole files. Each local
  option runs on the whole file, on 200 ms chunks with the model restarting every chunk, and on
  200 ms chunks with 1 s of past audio as warm-up. It reports WER, false barge-ins and an "edge
  jump" score that shows clicks at chunk edges. The live Krisp API already streams 30 ms frames,
  so its cached output is its streaming result.

## Two audio sets

1. **Controlled mixes (built by the code).** LibriSpeech test-clean utterances mixed with
   MUSAN background noise at several signal-to-noise ratios, plus a second LibriSpeech speaker
   at several levels. Seeded, so everyone gets the same audio.
2. **Real recordings.** A subset of the Krisp Voice Isolation Benchmark Dataset (real rooms,
   real headsets, a real second voice, human transcripts and segment labels). **This data is
   CC BY-NC 4.0. It is downloaded by you, to your machine, and is not included in or
   redistributed by this repository.** See `DATA_LICENSES.md`.

## Architecture

```
configs/default.yaml ──> config.py (pydantic) ──> factory.py (composition root)
                                                     │
          ┌──────────────┬───────────────┬──────────┼────────────┬──────────────┐
      Dataset        Enhancer        Transcriber   Metric      FrameVAD
   controlled.py      raw.py         faster_       wer.py      vad.py (Silero)
   krisp.py           rnnoise_...    whisper_...   bystander   simulator.py
                      deepfilter_...               dnsmos.py   (barge-in)
                      noisereduce_...              reference
                      krisp_reference              (STOI, SI-SDR)
                                                     │
         placement.py (where the isolator sits)    enhancers/cache.py (cached isolated audio)
         streaming.py (chunked decorator)                  │
                                pipeline.py (BenchmarkRunner) ──> results.py (CSV sink)
                                                     │
          report/aggregate.py ──> report/charts.py ──> report/sections.py ──> report/build.py
```

- Each component type is a small `Protocol` (`Enhancer`, `Dataset`, `Transcriber`, `Metric`,
  `FrameVAD`) with a `Registry`. The runner only knows the protocols; concrete classes are
  injected by `factory.py`.
- **One contract for every isolator.** `checked_enhance` enforces it: same sample rate, mono,
  same length, finite samples, float32 out. A broken plugin fails at the source with
  `EnhancerContractError`, and one parametrized test runs every enhancer (local and API) through
  the same checks, including pure digital silence. Network services add one more property
  (`RemoteEnhancer.concurrency`); nothing else in the code asks what kind of enhancer it holds.
- **Registries instead of `if` chains.** Placements (`placement.py`), config exporters
  (`picker/exporters.py`), enhancer builders and metric settings (`factory.py`) and report
  sections (`report/build.py`) are lists or registries. A new placement, export format or report
  section is one new entry, and the runner, picker, charts and app pick it up.
- **Small modules.** The isolated-audio cache (`enhancers/cache.py`) is shared by the benchmark
  and the picker and injected into both. Report sections, the web presenter and the telephony
  verdict live in their own modules.
- Pure logic (mixing, WER counts, bystander words, VAD segmentation, the barge-in simulator,
  aggregation) has no I/O and is unit tested with tiny synthetic fixtures.
- Downloads retry with exponential backoff. Runs are resumable: finished rows are skipped and
  processed audio is cached in `data/cache/`.
- Logs are JSON lines on stderr.

## How to extend

Add an isolation option:

```python
# src/vibench/enhancers/my_enhancer.py
from vibench.audio import AudioClip
from vibench.enhancers.base import ENHANCERS


class MyEnhancer:
    name = "my_enhancer"
    general = True  # can process any audio

    def enhance(self, clip: AudioClip) -> AudioClip:
        cleaned = clip.samples  # your processing here (16 kHz mono float32 in and out)
        return clip.with_samples(cleaned)


@ENHANCERS.register("my_enhancer")
def _factory(**_: object) -> MyEnhancer:
    return MyEnhancer()
```

Then add `"vibench.enhancers.my_enhancer"` to `PLUGIN_MODULES` in `factory.py` and
`my_enhancer` to `enhancers:` in the config. Metrics (`METRICS`), datasets (`DATASETS`),
transcribers (`TRANSCRIBERS`) and VADs (`VADS`) work the same way. No core code changes.
The contract test in `tests/test_enhancer_contract.py` takes one more line for a new option.

Add an export format for the picker (for example another framework):

```python
from vibench.picker.exporters import FunctionExporter, register

register(FunctionExporter("myframework", "My framework", "my_agent.py", "python", my_render))
```

`my_render(plan)` returns the file text. The run folder, the Downloads list,
and `--export-config my_agent.py` pick it up on their own. The file is offered as a download;
the app and the reports never show source code.


## Voice isolation picker

The picker answers one question for a team: *on our own recordings, which isolation option
should sit in front of our voice agent, and where?* It reuses the benchmark's enhancer, VAD,
transcriber and metric plugins.

**What it does**

1. Takes a few recordings. For each file it uses, when present: a reference transcript
   (`call1.txt`, or pasted in the UI), speaker labels (`call1.segments.json` with
   `primary` / `mix` / `secondary` / `noise` spans, or an Audacity `call1.labels.txt`).
   Files identical to a downloaded Krisp benchmark recording get its transcript and labels.
   Without a transcript, WER is shown as *pseudo-WER* against the raw Whisper transcript and is
   not scored.
2. Runs every option (raw, RNNoise, DeepFilterNet3, noisereduce, Krisp) in three placements:
   isolate then VAD (VAD and STT hear isolated audio), VAD on raw audio with STT on isolated
   audio, and a split path (VAD hears isolated audio, STT hears raw audio). STT always
   receives the VAD-gated stream, as in a live agent.
3. Measures WER, bystander words per minute, false VAD triggers and false barge-ins per minute,
   missed target speech, turn-start delay and real-time factor. Extra diagnostics (below) are
   reported next to the ranking and do not change the score unless you give them a weight.
4. Ranks configurations with a transparent score: each metric is min-max normalized among the
   options (0 best, 1 worst), weighted, and `score = 1 - weighted sum / total weight`. Options
   over the latency budget (algorithmic delay plus RTF x 20 ms chunk) are left out with the
   reason shown. Weights, presets per scenario and latencies are in `configs/default.yaml`.
5. Explains the result in plain words, plays raw, winner and runner-up side by side with a
   transcript diff, adds an enterprise readiness scorecard and a plain-language architecture
   summary, and writes `report.md`, `tradeoff.png`, `enterprise.png`, CSVs, downloadable
   pipeline files and the processed audio to
   `outputs/picker/runs/<run id>/` (kept out of git).

**Use it**

```bash
make setup                                   # Python 3.11 venv and pinned dependencies
cd web && npm install && npm test && npm run build   # picker UI tests and production build
make app                                     # http://127.0.0.1:7861
.venv/bin/python -m vibench pick --input my_calls/ --budget-ms 100 --scenario call_center
```

The picker UI is a static web app (React, Vite, Tailwind) served by a thin Starlette
process. `make app` builds `web/dist` and listens on port 7861. The page talks to
`/api/*` for saved runs, uploads, quick samples, audio playback, and downloads.

The same bundle also runs with no Python process. `web/public/demo` is a saved run
exported as JSON. `npm run build:static` sets `VITE_DATA_MODE=static`, so the page
never probes `/api/health` and loads that demo directly:

```bash
cd web && npm run build:static && npm run preview
```

`VITE_DATA_MODE=live` forces the JSON API. The shipped demo replays saved measurements
and does not call the Krisp API.

`--transcripts refs.json` (file name to text) and `--scenario any|phone|call_center|open_office`
are optional. In the app, start at **Browse benchmarks** to open a saved run or go directly
to its **Downloads**. Downloads include the available report, CSVs, pipeline files, and
listening WAVs. A run or download page can be bookmarked on the same app instance.

Use **New benchmark** to attach recordings and run, or open **Try a sample** for a preset.
**Settings** contains optional evaluation, transcript, and deployment inputs. The result
opens with a recommendation and key metrics, with charts and deployment analysis under
**Details**.

To use live Krisp, set `KRISP_API_KEY` in the runner's local `.env`, restart the app, and
enable **Include Krisp**. Uncached audio can be sent to Krisp and may consume API credits.
The toggle indicates when it can only use published or cached output. Leaving it off keeps
the comparison local.

**Live voice agent**

Build the web client with Node.js 20 or newer. Open **Live test** to talk to the agent
from the browser and review the saved transcript,
notes, and action items in **Calls**. The optional Pipecat worker runs separately and
includes a raw baseline and Krisp Cloud or VIVA routes.
See [Live voice agent](docs/live-agent.md) for setup, provider keys, and the verification flow.

**Phone calls and notes**

The **Calls** workspace shows transcripts, summaries, notes, and action items from inbound
phone calls, with Markdown downloads. The separate phone worker uses Twilio Media Streams,
Krisp Voice Isolation, and OpenAI. See the [phone agent setup](docs/phone-agent.md).

**Diagnostics, presets and exports**

Each check maps to a failure that voice-agent builders report often in public issue trackers and forums.

| Check | What it tells you |
|---|---|
| 8 kHz telephony (`--telephony-check`) | Runs every option again through a simulated G.711 phone channel (300 to 3400 Hz, 8 kHz, mu-law). If raw audio wins there, the report says "Bypass on 8 kHz telephony". |
| Onset loss and short turns | Measures how many dB the first 150 ms of each target turn lose, and how many turns of 1 s or less the VAD misses ("yes", "no", "okay"). Suggests more speech padding when onsets get clipped. |
| Digital silence and hallucinations | Measures how much of the output is near-digital silence and how many words an ungated Whisper pass writes into no-speech time. Suggests comfort noise around -60 dBFS and `vad_filter=True`. |
| VAD threshold sweep | Re-runs the turn simulation over thresholds 0.2 to 0.7 for each stream and flags when the configured threshold needs retuning. |
| Placement | Explains split path, isolate then VAD, VAD then isolate, or bypass, and why. |
| Cost at scale (`--monthly-hours`) | Estimates CPU cores from the measured real-time factor and compares API list prices. These are estimates, not quotes. |
| Enterprise readiness (`--compliance`, `--network`) | Scores quality, latency budget, capacity and cost, compliance, reliability and integration as pass, conditional, fail or not measured, with the reason for each. See below. |
| Integration files (`--export-config`) | Writes downloadable files for the recommended setup: YAML, JSON, a plain Python sketch, a **Pipecat** processor and a **LiveKit Agents** worker. The Pipecat and LiveKit files wire the winning placement for real, including the split path (isolated audio to the VAD, raw audio to the STT). |
| Transcript diff | Plays raw, winner and runner-up side by side and marks missing, wrong, bystander and hallucinated words. |

Demo presets in the app: **Mixed demo**, **Krisp only** and **Telephony check (8 kHz)**. The telephony preset builds short synthetic calls from local LibriSpeech files on first use. Nothing in `data/` is committed.

```bash
vibench pick --input data/my_calls --scenario phone --budget-ms 100 \
  --telephony-check --monthly-hours 1000 --export-config outputs/pipeline.yaml
vibench app --port 7861
```

Each run folder also holds `tradeoff.png`, `telephony_summary.csv`, `vad_sweep.csv`, `costs.csv`, `pipeline.yaml`, `pipeline.json`, `pipeline_example.py`, `pipecat_pipeline.py` and `livekit_agent.py`.

**Pipecat and LiveKit exports.** Both files were run against pipecat-ai 1.18 and
livekit-agents 1.9 with test audio:

- `pipecat_pipeline.py` defines `IsolationTap`, one processor placed right after
  `transport.input()`. It runs the isolator once per frame and sends the VAD one stream and the
  STT the other. RNNoise and Krisp map to Pipecat's own `RNNoiseFilter` and `KrispVivaFilter`
  (the Krisp one needs Krisp's SDK and keys). Pipecat ships no DeepFilterNet or noisereduce
  filter, so those files say so and leave a clear placeholder.
- `livekit_agent.py` handles isolate then VAD on the room input: Krisp through LiveKit's own
  noise cancellation (`BVC()`, or `BVCTelephony()` when the phone check says so), other options
  through an `Isolator` frame processor. For the split path it wraps Silero in an `IsolatedVAD`
  that hears isolated frames while the STT keeps the raw track. For VAD then isolate it
  isolates inside `stt_node`. LiveKit's Krisp filter only runs on the room input, so the file
  says where to put another isolator for the split path.

`--monthly-hours` and the cost table use list prices from `configs/default.yaml` and a
configurable peak factor. They are estimates, not quotes.

**Enterprise readiness, capacity and resilience**

- *Latency budget.* For each option and deployment (on-prem SDK or cloud API) the analyzer adds
  frame time, model lookahead, measured compute (p50 and p95 RTF x frame) and network round trip,
  and checks the total against 300 ms and 500 ms voice-to-voice budgets. Network profiles are
  labelled planning assumptions under `picker.enterprise` (defaults in `picker_config.py`, override
  them in the YAML); `vibench enterprise` also measures
  the TCP round trip from your machine to the Krisp endpoint and adds it as the `measured`
  profile.
- *Capacity and unit economics.* Streams per core from the measured RTF at a target
  utilization, cores needed and monthly cost at 100k and 1M minutes per month, next to API list
  prices. Every price is a labelled assumption; SDK prices show as "Enterprise quote".
- *Compliance gate.* HIPAA, PCI DSS, GDPR / EU residency, zero egress (air-gapped) and SOC 2 rules
  per deployment, each with its reason. Pick them with `--compliance hipaa,pci_dss` in the CLI
  or the checkboxes in the app.
- *Resilience.* `ResilientEnhancer` wraps any enhancer with a timeout, a circuit breaker
  (closed, open, half-open) and a fallback chain (primary, local, raw), and records calls,
  fallbacks, timeouts, circuit opens and p95 latency. Turn it on with `picker.resilience.enabled`.
- *8 kHz narrowband check and failover drill.* `make enterprise` (or `vibench enterprise`) runs
  the narrowband check on local audio with cached Krisp output only, a failover drill that
  injects outages and slow calls into a replay of cached Krisp output, and the network probe.
  `make report` turns them into tables and charts in `outputs/report.md`.
- `VIBENCH_KRISP_OFFLINE=1` makes the Krisp option replay cached output only, so a demo or test
  never calls the paid API.

**Krisp**

- With `KRISP_API_KEY` set in the environment, the Krisp option calls the Krisp Voice Isolation
  API (session token from `POST /v2/sdk/tokens/session`, then the
  `wss://streaming.krisp.ai/voice-isolation` WebSocket with 30 ms PCM frames). The key is read
  from the environment only, never written to config or logs. API use is billed by Krisp.
- **`.env` loading:** `vibench` reads a `.env` file from the working directory (then from the
  project root) at startup, so `KRISP_API_KEY=...` there is enough for `vibench pick` and
  `vibench app`. A variable already set in your shell always wins over `.env`; an empty one is
  filled from the file. `.env` is git-ignored, and the loader logs only variable names, never
  values.
- **Live check (from one location in India, about 23 s of audio):** token exchange
  took 0.3 to 0.9 s, the WebSocket opened in about 1.1 s and sent `ready` about 0.25 s later.
  Every frame came back (bytes in equal bytes out, no NaNs, no truncation). The model output
  lags the input by about 15 ms, which the aligner removes. The median round trip per 30 ms
  frame was about 250 ms (p95 about 340 ms), and the close handshake took about 1.3 s. The
  picker's latency estimate covers the frame and model only, so measure the round trip from
  your own servers before using a tight budget. The reported RTF of a streaming API includes
  the real-time pacing, so it stays above 1.
- Without a key, the Krisp option uses Krisp's published processed files (`vi_2_5_default`)
  for recordings that match the downloaded Krisp benchmark set, and shows
  "needs API key" for any other file.
- Other cloud APIs (ElevenLabs, ai-coustics, NVIDIA) can be added as enhancer plugins; see
  [docs/commercial-apis.md](docs/commercial-apis.md).

**Code**

```text
src/vibench/picker_config.py          typed picker config (weights, latencies, Krisp API)
src/vibench/envfile.py                zero-dependency .env loader (shell env wins)
src/vibench/datasets/user_folder.py   a folder of recordings plus sidecars
src/vibench/datasets/krisp_index.py   recognizes Krisp benchmark files by content hash
src/vibench/enhancers/krisp_api.py    Krisp API enhancer (injected HTTP and WebSocket clients)
src/vibench/picker/engine.py          runs options x placements (components injected)
src/vibench/picker/scoring.py         pooling, budget filter, weighted ranking
src/vibench/picker/explain.py         plain-language recommendation from the numbers
src/vibench/picker/diagnostics.py     onset loss, short turns, silence, hallucinations, VAD sweep
src/vibench/picker/telephony.py       G.711 8 kHz channel simulator
src/vibench/picker/advice.py          placement, telephony and tuning advice from the numbers
src/vibench/picker/cost.py            monthly hours to CPU cores and API cost
src/vibench/placement.py              placement registry (none, isolate then VAD, VAD then isolate, split)
src/vibench/streaming.py              chunked-processing decorator and the edge-jump score
src/vibench/enhancers/cache.py        isolated-audio cache shared by the benchmark and the picker
src/vibench/picker/snippets.py        copy-ready YAML, JSON and Python pipeline config
src/vibench/picker/frameworks.py      Pipecat and LiveKit exports (templates in picker/templates/)
src/vibench/picker/exporters.py       export-format registry used by the CLI, app and run folder
src/vibench/picker/diff.py            transcript word diff (missing, wrong, bystander)
src/vibench/picker/charts.py          trade-off chart PNG
src/vibench/picker/demo.py            demo presets (mixed, Krisp only, telephony)
src/vibench/picker/report.py          report.md, CSVs, run.json, playback audio
src/vibench/picker/service.py         use-case layer shared by CLI and app
src/vibench/picker/factory.py         composition root (options, models, dataset)
src/vibench/app/web/                  JSON API and static host (Starlette)
src/vibench/calls/                    call records, structured notes and Markdown export
src/vibench/live_agent.py             launcher contract for the live agent routes
src/vibench/krisp_protocol.py         Krisp handshake, errors and retries
examples/live_agent/                  Pipecat worker for browser and phone calls
web/                                  React picker UI (Vite, Tailwind, Recharts)
```

## Results summary

Run on an Apple M1 Pro (macOS 27.2.1) with faster-whisper `base.en` (CPU, int8, beam 1).
Full tables, charts and limits are in `outputs/report.md`, `outputs/summary/` and `outputs/charts/`.
This is a small subset (24 utterances per controlled condition, 20 Krisp recordings per scenario,
18 recordings in the order test), so differences of a point or two of WER may be noise. The live
Krisp API arm (VIVA-tel model, 100% suppression) was run from one location in India.

**Controlled mixes, corpus WER (%)**

| Condition | Raw | RNNoise | DeepFilterNet3 | noisereduce | Krisp API (live) |
|---|---|---|---|---|---|
| Noise 20 dB | 4.9 | 6.0 | 5.8 | 7.5 | 5.3 |
| Noise 10 dB | 5.3 | 7.8 | 6.7 | 11.1 | 6.0 |
| Noise 5 dB | 6.7 | 12.9 | 8.4 | 14.0 | 7.8 |
| Noise 0 dB | 16.6 | 25.1 | 20.6 | 27.9 | 15.7 |
| Second speaker 10 dB | 10.0 | 35.0 | 14.2 | 20.0 | 22.0 |
| Second speaker 5 dB | 24.8 | 69.8 | 58.5 | 38.1 | 55.7 |
| Second speaker 0 dB | 82.9 | 92.2 | 91.8 | 84.9 | 85.1 |

On clean-voice-plus-noise mixes, raw audio was hard to beat: only the live Krisp API matched or
slightly beat it at 0 dB noise (15.7% against 16.6%). The suppressors did improve how the audio
measures and sounds at low SNR: at noise 0 dB, DeepFilterNet3 raised STOI from 0.775 to 0.869
and DNSMOS OVRL from 1.55 to 3.04 (Krisp API: 0.837 and 2.54). With a second speaker in the
mix, every suppressor, including the live Krisp API, made WER worse than raw.

**Krisp real recordings, corpus WER (%)**

| Scenario | Raw | RNNoise | DeepFilterNet3 | noisereduce | Krisp VI 2.5 (published) | Krisp API (live) |
|---|---|---|---|---|---|---|
| Work | 40.8 | 29.4 | 27.0 | 56.3 | 12.4 | 13.1 |
| Call center | 23.9 | 20.2 | 22.0 | 23.6 | 15.4 | 12.6 |
| Phone calls | 7.9 | 27.6 | 17.8 | 12.3 | 11.7 | 10.4 |
| All | 24.8 | 24.8 | 22.4 | 30.3 | 13.6 | 12.2 |

On Work and Call center, isolation helped: RNNoise and DeepFilterNet3 lowered WER on both
(noisereduce only on Call center, and barely), and the two Krisp arms were clearly best (12.2% and 13.6% over all 60 recordings, against 24.8% raw).
The live API matched Krisp's published output closely (it was 1.4 points better overall, and
within a point on Work). On Phone calls, raw had the lowest WER (7.9%); the closest were the live Krisp
API (10.4%), the published output (11.7%) and noisereduce (12.3%), while RNNoise raised WER to 27.6%.

Bystander words per minute on Work: raw 54.3, RNNoise 19.6, DeepFilterNet3 24.6, Krisp
published 0.3, Krisp API (live) 1.9. False barge-ins per minute on Work: raw 3.43, RNNoise 1.99,
DeepFilterNet3 2.10, Krisp published 0.66, Krisp API (live) 0.55.

**Speed:** median real-time factor noisereduce 0.0066, DeepFilterNet3 0.0638, RNNoise 0.0733.
The live Krisp API run is a network stream sent at real-time pace, with a median wall time of
about 1.95 times the audio length including session setup. That is not a CPU speed.

**Placement test (18 recordings, 6 per scenario).** Raw audio with no isolation: WER 28.6%, 3.58
false barge-ins per minute. Where the isolator sits changes the result more than which isolator
you pick:

| Option | Placement | WER % | False barge-ins/min | Bystander words/min | Missed target % | Turn-start delay ms |
|---|---|---|---|---|---|---|
| Krisp API (live) | isolate then VAD | 12.4 | 0.16 | 0.7 | 7.5 | 113 |
| Krisp API (live) | VAD then isolate | 12.0 | 3.58 | 0.5 | 5.9 | 85 |
| Krisp API (live) | **split path** | **11.8** | 0.16 | 0.2 | 7.5 | 113 |
| DeepFilterNet3 | isolate then VAD | 24.0 | 1.79 | 33.7 | 7.9 | 134 |
| DeepFilterNet3 | VAD then isolate | 25.5 | 3.58 | 38.0 | 5.9 | 85 |
| DeepFilterNet3 | **split path** | **23.3** | 1.79 | 34.8 | 7.9 | 134 |
| RNNoise | isolate then VAD | 25.6 | 1.46 | 20.5 | 12.4 | 144 |
| RNNoise | VAD then isolate | 25.0 | 3.58 | 19.5 | 5.9 | 85 |
| RNNoise | **split path** | **24.7** | 1.46 | 30.7 | 12.4 | 144 |

- Running the VAD on isolated audio (isolate then VAD, or the split path) cut false barge-ins
  per minute from 3.58 to 0.16 with the live Krisp API, to 1.79 with DeepFilterNet3 and to 1.46
  with RNNoise. The cost was more missed target speech and a longer turn-start delay.
- The split path keeps those barge-in numbers and gives the STT the raw audio, so isolation
  artifacts cannot cost words. Its WER was the lowest of the three placements for all four
  options: by 0.1 to 2.2 points for Krisp, DeepFilterNet3 and RNNoise (small; a few words on 18
  files) and by 6.8 points for noisereduce (27.1% against 33.9% and 34.5%). The trade is bystander words: with RNNoise 30.7 against 20.5, because
  the raw STT stream still carries the bystander.
- **Phone calls** (6 recordings) show the split path best. Raw audio had
  6.7% WER but 12.13 false barge-ins per minute. With the live Krisp API: isolate
  then VAD 9.4% WER, VAD then isolate 8.9%, **split path 6.0%** (raw 6.7%), and 0.00 false
  barge-ins per minute against 12.13 for raw. DeepFilterNet3 on the same calls: 12.7%, 13.1%
  and 7.1% for split. RNNoise: 31.4%, 31.8% and 21.2% for split, but it also missed 24.5% of
  target speech. In this set the split path made an isolator beat raw audio on false
  barge-ins without paying its word error cost.

**Streaming check (18 recordings, 200 ms chunks, 1 s warm-up, output delay allowed as
lookahead).** Offline numbers assume the whole file is processed at once. Cut into 200 ms chunks
with the model restarting each time, the audio gets clicks at the chunk edges: the edge-jump
score (1.0 is invisible) went from 0.98 to 2.47 for RNNoise, 0.96 to 2.87 for DeepFilterNet3
and stayed at 0.97 to 0.98 for noisereduce. Feeding 1 s of past audio before each chunk brought it
back to 1.12 for RNNoise and 1.06 for DeepFilterNet3. The live Krisp API streams natively and
scored 1.00. Word error moved in both directions and is noisy on this size: RNNoise 24.0% whole
file against 31.4% chunked (31.2% with warm-up), DeepFilterNet3 30.1% against 21.2% (21.5%),
noisereduce 31.4% against 27.9% (27.0%), and Krisp API (native stream) 13.5%. The reliable
finding is the clicks and the dependence on how the wrapper feeds the model, not a direction
for WER. Test your own framework's chunk size before you trust an offline score.

**Extra Krisp spend for the placement and streaming checks:** $0. They reuse the isolated
audio already cached from the main run, and a guard in the run raised an error if the API was
called.

**Whisper on near-silence (10 s clips with no speech):** without Whisper's VAD filter, it wrote
invented words on some clips for every option except noisereduce, for example "you" on digital
silence and "Okay." on ambient-noise clips (the live Krisp API wrote "you" on silence and
low-level white noise, and "Okay. Okay." on one ambient clip). With the VAD filter on, every
clip gave 0 words except DeepFilterNet3 on ambient noise 3, which still gave "Okay. Okay.".

**Cost of the live run:** the full live Krisp pass streamed about 91 minutes of audio (168
controlled mixes plus the 60 Krisp recordings) plus about 1 minute of near-silence clips. About
$0.27 at the $0.18 per hour list price, plus a small, unmetered overhead from retried streams.

## Limits

- Small subset. One speech-to-text model. Compare options within a run, not against other
  published numbers.
- The controlled second-speaker mixes are harsh (the second voice is as loud as the target at
  0 dB), and no option solves them. Real recordings behave differently, so test your own audio.
- The live Krisp arm depends on the network path, the model served on the day, and your
  account's limits. Measure the round trip from your own servers before relying on a tight
  latency budget.

## License and data

Code: MIT (`LICENSE`). Third-party data and models are listed in `DATA_LICENSES.md`.
**The Krisp Voice Isolation Benchmark Dataset and Krisp's processed outputs are CC BY-NC 4.0
(non-commercial).** They are downloaded to your machine by `make data` and are not included in or
redistributed by this repository. Please keep any use of them non-commercial and credit Krisp
Technologies, Inc.

## Support

If this project helped you, you can [buy me a coffee](https://buymeacoffee.com/santoshshin).
