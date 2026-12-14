# Benchmark methods

[Documentation](index.md) · [Picker](picker.md) · [Measured results](results.md) · [Verification](verification.md)

Use the **benchmark** to compare isolation methods on a fixed set of recordings. Use the
**[picker](picker.md)** to rank an isolator and its position in a voice agent on your own
recordings. Both use the same speech recognizer. The picker gates the audio before
transcription, which changes how to interpret word error rates.

## Contents

- [Choose a workflow](#choose-a-workflow) · [Environment](#environment) · [Workspace and static reader](#workspace-and-static-reader)
- [Krisp access and replay](#krisp-access-and-replay) · [Cache and run identity](#cache-and-run-identity)
- [Run the benchmark](#run-the-benchmark) · [Benchmark outputs](#benchmark-outputs)
- [Isolation methods](#what-it-compares) · [Placement](#placement-and-speech-gating) · [Audio sets](#two-audio-sets)
- [Metrics](#what-it-measures) · [Audio quality and streaming](#audio-quality-and-streaming)
- [Architecture](#architecture) · [Extensions](#how-to-extend)

## Choose a workflow

| Goal | Start here | What happens |
|---|---|---|
| Read the recorded study | [Report](../outputs/report.md), [CSV summaries](../outputs/summary/) and [charts](../outputs/charts/) | Open the committed results directly. No installation required. |
| Explore the interface | Open the saved benchmark in **Benchmarks** | The app reads a [bundled demo](../web/public/demo/). Its listening clips are synthetic tones. Transcript examples illustrate recognition errors separately. |
| Evaluate your own calls | [New benchmark](picker.md) or `vibench pick` | The picker measures the supplied files and writes a new run. Existing enhanced audio can be reused. |
| Reproduce the study | [Run the benchmark](#run-the-benchmark) with `VIBENCH_KRISP_OFFLINE=1` for cache replay | The runner prepares the two datasets, scores available methods and builds a report from local measurements. |
| Test a conversation | [Browser agent](live-agent.md) or [phone agent](phone-agent.md) | The separate worker uses its own provider settings. The scripted demo call replays illustrative events. |

### Environment

Run these examples from the repository root in a POSIX shell. See the [project overview](../README.md). The [Makefile](../Makefile)
targets macOS and Linux, with GNU Make, `uv` and Python 3.11. The Linux setup adds the
PyTorch CPU wheel index. The web build also needs npm and Node.js 22.14 or newer.
The [reference run](results.md#results-summary) used macOS on Apple silicon. Timings depend on the
machine and the runtime.

```bash
make setup
.venv/bin/python -m vibench --help
.venv/bin/python -m vibench info
```

`make setup` creates `.venv`, installs the [pinned packages](../requirements.lock) and
copies `.env.example` to `.env` if missing. `info` prints the platform, package versions
and resolved configuration. All commands accept `--config PATH` and `--log-level LEVEL`.
The defaults are [configs/default.yaml](../configs/default.yaml) and `INFO`.
Relative paths resolve from the working directory. The CLI writes structured logs to stderr.

### Workspace and static reader

```bash
VIBENCH_KRISP_OFFLINE=1 make app
```

Open <http://127.0.0.1:7861>. Use `VIBENCH_KRISP_OFFLINE=1 make app PORT=7870` to change the port.
This target installs web dependencies, builds `web/dist` and serves it with the Starlette
API. To start the server against an existing build, run
`VIBENCH_KRISP_OFFLINE=1 .venv/bin/python -m vibench app --host 127.0.0.1 --port 7861`.
Keep the server on loopback when working with private recordings.

To open just the saved example without Python, use the static build.

```bash
(cd web && npm ci && npm run build:static && npm run preview)
```

The preview defaults to <http://127.0.0.1:4173>. The static build sets
`VITE_DATA_MODE=static` and reads JSON under `/demo/`. It skips the API health check.
The normal build checks `/api/health` and falls back to the reader when the API is
unavailable. `VITE_DATA_MODE=live` forces API access. Both builds write to `web/dist`.
Run `VIBENCH_KRISP_OFFLINE=1 make app` to restore the normal build before creating runs or opening calls.

## Krisp access and replay

**For a run that uses no paid isolation requests, set `VIBENCH_KRISP_OFFLINE=1` on the
benchmark or picker command.** This setting takes precedence over a configured API key.
The following behavior applies to the default configuration when the Krisp option is included.

| Environment | Full benchmark | Picker |
|---|---|---|
| Offline flag set, with or without a key | Reads the API cache. The published reference remains a separate option. | Reads the picker API cache only. Missing files are unavailable. |
| Offline flag unset, no key | Skips the API and scores available published outputs. | Uses published VI 2.5 output for exact matches to locally downloaded benchmark files. |
| Offline flag unset, key present | Scores published output separately and can stream uncached audio to the API. | Can stream uncached inputs to the API, including the extra audio generated by the phone check. |

The CLI loads `.env` from the working directory and then the project root. Nonempty shell
values take precedence. A blank shell value can be filled from the file. The default key
name is `KRISP_API_KEY`. Restart the app after changing settings. In **New benchmark**,
leave **Include Krisp** off to omit it. The CLI uses the configured `picker.options`.

The offline flag controls the benchmark and picker Krisp API client. **Data preparation,
model downloads, font downloads and the optional TCP probe can still use the network.**
`HF_HUB_OFFLINE=1` limits Hugging Face Hub requests when its files are already cached.
For a disconnected review, open the committed report or an existing static build.

### Historical API timing and cost

The [recorded API session](results.md#historical-api-timing-and-cost) separates
frame round trips, session setup and estimated charges for the study.

### Cache and run identity

| Reused item | Default path | Identity |
|---|---|---|
| Controlled mixes | `data/controlled/manifest.json` | Preparation reuses an existing manifest. |
| Benchmark audio | `data/cache/enhanced/<enhancer>/` | Dataset recording key, with slashes replaced by double underscores |
| Picker audio | `data/cache/picker/<enhancer>/` | First 24 hex characters of the input file's SHA-256 digest |
| Benchmark progress | `outputs/results/*.csv` | Completed row keys, such as dataset, recording and enhancer for `main.csv` |
| Picker history | `outputs/picker/runs/<run-id>/` | New UTC timestamp and random suffix per run |

The two audio caches use separate keys. A saved report or demo supplies no API cache.
A cached WAV can have an adjacent `.rtf` file with the original timing. Replay reuses that
timing when present. Missing timing is unavailable. Cached WAVs use 16-bit PCM, so a
fresh in-memory float32 result can differ slightly from replay.

**To resume**, rerun with the same inputs, code, settings and paths. Check the cache
before enabling live processing. The benchmark can prefill missing API audio before it
checks completed CSV rows.

**To start a fresh experiment**, copy the YAML and set a new `paths.output_dir`.
For new audio or changed enhancer settings, also choose a fresh `paths.data_dir` and
prepare the data there. For picker experiments, set `picker.cache_dir` and
`picker.output_dir` separately. Cache keys and CSV progress omit some configuration
and model details. Older caches created with fallback enabled may include fallback audio
under the primary name. A fresh cache with live processing enabled can incur new charges.

## Run the benchmark

The commands below use the default directories. **Generating the report replaces the
tracked summaries, charts and report at those paths.** To keep the original study intact,
set `paths.output_dir` in a copy of the YAML and pass `CONFIG=path/to/copy.yaml` to each
Make target.

```bash
make data
VIBENCH_KRISP_OFFLINE=1 make bench
make report
```

| Make target | CLI command | Scope |
|---|---|---|
| `make data` | `prepare` | Downloads source audio and metadata, builds seeded mixes and retrieves the published reference. |
| `make bench` | `run` | Scores full recordings and runs the enabled placement, streaming and near-silence checks. |
| `make enterprise` | `enterprise` | Adds optional narrowband and failover measurements. By default it also opens TCP connections to `streaming.krisp.ai` without audio or credentials. Run before `make report` to include these results. |
| `make report` | `report` | Reads local result rows and regenerates the report. It may download the Roboto font. |
| `make all` | `all` | Runs the four stages above, including the network probe by default. |

To skip the probe, set `enterprise_checks.probe_network` to `false` in the YAML.
Placement and streaming reuse remote outputs from the main pass and skip cache misses.

### Near-silence, narrowband and failover

The main and near-silence passes can generate new API requests in live mode.
The [narrowband and failover checks](picker.md#narrowband-and-failover-checks) use cached Krisp output only.
Review the [results for these checks](results.md#near-silence-narrowband-and-failover)
to see how recognition changes during silence, after a phone codec and during outages.

### Benchmark outputs

The runner writes measurement rows and run metadata under `outputs/results/`.

| File or directory | Contents |
|---|---|
| `run_info.json` | Environment and resolved settings written at the start of `run` |
| `main.csv` | Per-recording hypotheses, timing, quality metrics and available turn data |
| `order_test.csv`, `streaming.csv`, `near_silence.csv` | Per-recording or per-clip rows for enabled checks |
| `narrowband.csv`, `resilience.csv`, `resilience_timeline.csv`, `network_rtt.json` | Optional enterprise results, subject to available inputs and a successful probe |

The report step writes aggregated CSVs to `outputs/summary/`, PNGs to `outputs/charts/`
and the Markdown report to `outputs/report.md`. The short examples in `outputs/audio/`
come from controlled mixes only.

A fresh checkout contains the aggregate study artifacts. Rebuilding the report requires a
local `outputs/results/main.csv`. Check the row counts and the logs for skipped or failed
methods before comparing aggregates. Different methods can have different coverage.

## What it compares

| Method | Benchmark ID | Input and processing |
|---|---|---|
| Raw | `raw` | Unprocessed baseline |
| RNNoise | `rnnoise` | Local recurrent neural denoiser |
| DeepFilterNet3 | `deepfilternet` | Local neural speech enhancement |
| noisereduce | `noisereduce` | Local spectral gating with noncausal smoothing |
| Krisp VI 2.5 | `krisp_reference` | Published `vi_2_5_default` output for matched recordings |
| Krisp API | `krisp_api` | VIVA-tel at 100% suppression by default, streamed live or read from cache |

The picker resolves its single `krisp` option according to [access mode](#krisp-access-and-replay).
The local VIVA SDK appears as a deployment scenario and an optional live-call backend.
The benchmark has no separate local VIVA measurement.

### Placement and speech gating

Voice activity detection (VAD) determines when speech is present. Speech to text (STT)
produces the transcript. The placement test and picker zero samples outside the VAD
regions before sending the selected stream to STT. This preserves timestamps.

| Placement | Configuration ID | VAD input | STT input before gating |
|---|---|---|---|
| Raw baseline | `none` | Raw | Raw |
| Isolate then VAD | `isolate_then_vad` | Isolated | Isolated |
| VAD then isolate | `vad_then_isolate` | Raw | Isolated |
| Split path | `split` | Isolated | Raw |

### Placement test

The split path keeps the original speech samples inside the gate. A late decision can
still clip a word, and any bystander speech inside the gate reaches STT. The main
benchmark and streaming check transcribe the full stream and evaluate VAD separately.
Compare placements against the [gated raw row](results.md#placement-test) from the same test.

## Two audio sets

### Controlled mixes

The default seed is 1234. Each of 24 LibriSpeech test-clean utterances is paired with
MUSAN background noise at signal-to-noise ratios of 20, 10, 5 and 0 dB and with a
second speaker at signal-to-interference ratios of 10, 5 and 0 dB. These
[168 mixes](results.md#controlled-mixes) retain a clean target reference. At 0 dB the
two sources have equal power.

### Real recordings

The benchmark selects the first 20 file IDs in sorted order for each of Work, Call center
and Phone calls in the Krisp Voice Isolation Benchmark Dataset. Human transcripts and
speaker labels support the [text and turn metrics](results.md#real-recordings).
Placement and streaming each use the first six recordings per scenario by default.

Krisp Technologies, Inc. provides the recordings and published processed outputs under
**CC BY-NC 4.0**. `make data` downloads these files locally. The repository excludes them.
See [data and model licenses](../DATA_LICENSES.md) for attribution and terms.

## What it measures

The default pipeline downmixes to mono and resamples to 16 kHz. It uses faster-whisper
`base.en` on CPU with int8 computation, beam size 1, English normalization and word
timestamps. Whisper's internal VAD filter is off except in the explicit near-silence
comparison. Silero runs separately with threshold 0.35, minimum speech 100 ms,
minimum silence 200 ms and speech padding 100 ms.

| Measure | Definition | Interpretation |
|---|---|---|
| Word error rate (WER) | 100 × (substitutions + deletions + insertions) / total reference words | Lower is better. Pooling weights longer transcripts more heavily. Insertions can push WER above 100%. |
| Bystander words/min | Recognized words with midpoints inside eligible secondary-only or noise-only spans per minute of those spans | Includes false words on noise. Overlapping target and secondary speech belongs to `mix` and is excluded here. |
| False triggers/min | VAD regions that start inside a non-target span per eligible non-target minute | Counts repeated onsets. |
| False barge-ins/min | Simulated interruptions per eligible non-target minute | The simulated agent speaks during a non-target span and yields after at least 300 ms of continuous VAD overlap. It yields at most once per span. |
| Missed speech | Percentage of eligible target time outside VAD regions | Read alongside false barge-ins. A restrictive gate can reduce interruptions by missing speech. |
| Turn-start delay | Time to the first VAD overlap in a detected target span | The picker averages detected turns. The benchmark averages per-file means. Fully missed turns affect missed speech. |
| Real-time factor (RTF) | Enhancement wall time divided by clip duration | Lower is faster. Local warm-up is excluded. Remote RTF includes real-time pacing and session overhead. Published output has no compute measurement. |

**Check the denominator.** The default tolerance trims 300 ms from both ends of each
non-target span. Spans lasting 600 ms or less contribute no non-target time. The turn
simulator also skips target spans this short, then measures coverage over each remaining
target span's full duration. The [short-turn diagnostic](picker.md#diagnostics) checks brief replies separately.
A rate without eligible exposure is unavailable. A measured zero means the test had
exposure and saw no events.

### Audio quality and streaming

The benchmark reports DNSMOS P.835 predictions for speech (SIG), background (BAK) and
overall quality (OVRL) on a 1–5 scale. For labeled real calls it concatenates spans
containing target speech. Controlled mixes also support short-time objective intelligibility
(STOI) and scale-invariant signal-to-distortion ratio (SI-SDR, dB) against the clean target.
Higher values are preferable. These measures can move independently of WER.

### Streaming and speed

The streaming check compares whole-file processing with restarting each local model every
200 ms, then repeating with up to 1 second of past audio as warm-up. The wrappers allow
20 ms of lookahead for RNNoise and 40 ms for DeepFilterNet3. The edge-jump ratio compares
sample differences at boundaries with differences within 1 ms on either side. Values near
1 indicate similar jumps. Larger values flag possible clicks. Cached Krisp API output
is measured on its native 30 ms frame grid. See the [streaming results](results.md#streaming-and-speed).

## Architecture

The [architecture review](architecture-review.md) covers SOLID trade-offs and the widget
structure. The following map traces the code that produces a measurement.

| Stage | Source | Responsibility |
|---|---|---|
| Configuration | [CLI](../src/vibench/cli.py), [benchmark config](../src/vibench/config.py), [picker config](../src/vibench/picker_config.py) | Parse options, load the environment and validate YAML. |
| Assembly | [Benchmark factory](../src/vibench/factory.py), [picker factory](../src/vibench/picker/factory.py) | Resolve registries and inject datasets, enhancers, transcriber, metrics and VAD. |
| Audio | [Datasets](../src/vibench/datasets/), [enhancers](../src/vibench/enhancers/), [cache](../src/vibench/enhancers/cache.py) | Load inputs, enforce the output contract and save reusable audio. |
| Benchmark | [Runner](../src/vibench/pipeline.py), [placements](../src/vibench/placement.py), [streaming](../src/vibench/streaming.py), [CSV sink](../src/vibench/results.py) | Score individual conditions and resume completed rows. |
| Analysis | [Metrics](../src/vibench/metrics/), [turn simulator](../src/vibench/agent/simulator.py), [enterprise checks](../src/vibench/enterprise_checks.py), [report builder](../src/vibench/report/build.py) | Aggregate rows and render summaries, charts and Markdown. |
| Picker | [Service](../src/vibench/picker/service.py), [engine](../src/vibench/picker/engine.py), [file passes](../src/vibench/picker/passes.py), [scoring](../src/vibench/picker/scoring.py) | Share the same evaluation logic between CLI and browser. |
| Delivery | [Run writer](../src/vibench/picker/report.py), [exporters](../src/vibench/picker/exporters.py), [web API](../src/vibench/app/web/), [workspace](../web/src/) | Publish runs, serve playback and downloads, and display the results. |

## How to extend

### Add a local enhancer

Start with a pass-through implementation in `src/vibench/enhancers/my_enhancer.py`.
Replace the copy with your processing after testing the interface.

```python
from vibench.audio import AudioClip
from vibench.enhancers.base import ENHANCERS


class MyEnhancer:
    name = "my_enhancer"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        return clip.with_samples(clip.samples.copy())


@ENHANCERS.register("my_enhancer")
def _factory(**_: object) -> MyEnhancer:
    return MyEnhancer()
```

1. Add `vibench.enhancers.my_enhancer` to `PLUGIN_MODULES` in the benchmark factory.
   Add `my_enhancer` to the YAML `enhancers` list and to any desired placement or
   streaming checks. Add it to `picker.options` and define `picker.algorithmic_latency_ms`
   for the picker.
2. Preserve mono sample count, timing and sample rate. The [contract](../src/vibench/enhancers/base.py)
   checks shape, length, rate and finite values, then converts the output to float32.
   Include silence and a timing check in the [enhancer tests](../tests/test_enhancer_contract.py).
3. Check the report palette, labels, aggregation and exported pipeline mapping. Some
   charts and integration templates explicitly enumerate supported methods. Remote
   enhancers also declare `concurrency`. See [commercial API integration](commercial-apis.md).

Datasets, metrics, transcribers and VADs have their own registries. A new metric can
require updates to runner inputs, report columns and optional picker weights.
[Import tests](../tests/test_import_layers.py) guard against module cycles and keep
delivery code out of the picker.

### Add an export format

Register a renderer that accepts a `PipelinePlan` and returns file text. This example
assumes a separate module imported after `picker/exporters.py` during startup.

```python
from vibench.picker.exporters import FunctionExporter, register
from vibench.picker.snippets import PipelinePlan


def render_routes(plan: PipelinePlan) -> str:
    return f"VAD_INPUT = {plan.vad_input!r}\nSTT_INPUT = {plan.stt_input!r}\n"


register(FunctionExporter("routes", "Routing", "routes.py", "python", render_routes))
```

Test the run folder, download list and `--export-config routes.py`. The CLI validates
the suffix separately, so a new file extension also requires a CLI change.

## Benchmark and picker reference

### Voice isolation picker

[Run the picker](picker.md) to compare configurations on your own calls.

#### Recordings and labels

[Prepare audio, transcripts and speaker labels](picker.md#recordings-and-labels).

#### Picker flags

[Choose a scenario, latency budget and optional checks](picker.md#picker-flags).

### How the picker scores a run

[Review eligibility, scoring weights and tie breaking](picker.md#how-the-picker-scores-a-run).

#### How much evidence supports the result?

[Interpret missing references and scores of 1.0](picker.md#how-much-evidence-supports-the-result).

#### Diagnostics

[Inspect onset loss, short replies and the VAD sweep](picker.md#diagnostics).

### Deployment readiness

[Check the quality and latency criteria](picker.md#deployment-readiness).

#### Narrowband and failover checks

[Review the simulated phone channel and fault injection](picker.md#narrowband-and-failover-checks).

### Picker outputs and exports

[Find saved runs, audio and pipeline templates](picker.md#picker-outputs-and-exports).

### Results summary

[Compare measured results](results.md#results-summary) across [controlled mixes](results.md#controlled-mixes),
[real calls](results.md#real-recordings), [placements](results.md#placement-test) and [streaming modes](results.md#streaming-and-speed).

### Limits

[Read the study limitations](results.md#limits) before applying the findings to live calls.
