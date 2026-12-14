# Voice isolation picker

[Documentation](index.md) · [Benchmark methods](benchmark-reference.md) · [Measured results](results.md) · [Verification](verification.md)

Use your own recordings to compare raw audio and three [isolation placements](benchmark-reference.md#placement-and-speech-gating).
The picker measures what voice activity detection (VAD) hears and what speech to text (STT)
transcribes. It ranks the configurations and saves a report for each run.

- [Prepare recordings](#recordings-and-labels) · [Choose CLI flags](#picker-flags)
- [Understand scoring](#how-the-picker-scores-a-run) · [Check the evidence](#how-much-evidence-supports-the-result) · [Review diagnostics](#diagnostics)
- [Evaluate deployment readiness](#deployment-readiness) · [Find outputs and exports](#picker-outputs-and-exports)

## Start a run

Follow the [setup instructions](benchmark-reference.md#environment) to install the CLI
or [start the workspace](benchmark-reference.md#workspace-and-static-reader).
Set `VIBENCH_KRISP_OFFLINE=1` on the command to restrict the Krisp API option to
[cached audio](benchmark-reference.md#krisp-access-and-replay). In live mode, uncached
audio can be sent to Krisp and incur charges.

In the workspace, choose **New benchmark**, attach recordings and open **Advanced settings**
for evaluation, transcript and deployment inputs. Review the selected Krisp mode before
running. Open **Listen** to compare audio and transcript differences, **Details** for
analysis and **Downloads** for files.

**Use sample recordings** runs a new measurement with preset settings using data prepared
by `make data`. **Sample mixed set** uses controlled mixes and real recordings.
**Sample Krisp set** uses benchmark recordings. **Telephony check (8 kHz)** builds short
conversations from local speech and noise. The sample folders are created on demand under
`data/picker_demo/`.

## Recordings and labels

Put WAV, FLAC, OGG or MP3 files in one directory. The CLI reads the first 20 audio files
in sorted order by default, without recursing. The web API rejects uploads above the
configured recording limit or 40 MiB of files including sidecars. Give each recording a
distinct stem, even across formats and letter case.

```text
my_calls/
  call1.wav
  call1.txt
  call1.segments.json
  call2.flac
  call2.txt
  call2.labels.txt
```

Use a UTF-8 transcript of the target speaker in `call1.txt`. A nonempty override from
`--transcripts` or the UI takes priority. The CLI accepts a JSON object such as
`{"call1.wav": "yes please"}`. In the UI, paste one line per file, such as
`call1.wav: yes please`. An exact file hash match to a local Krisp recording can supply
missing transcripts and labels.

Use seconds for each interval, with finite values and `0 <= start < end`. For example,
`call1.segments.json` could contain the following intervals.

```json
[
  {"start": 0.0, "end": 1.2, "label": "noise"},
  {"start": 1.2, "end": 2.5, "label": "primary"},
  {"start": 2.5, "end": 3.5, "label": "mix"},
  {"start": 3.5, "end": 5.0, "label": "secondary"}
]
```

Use `primary` for the target alone, `mix` for overlapping voices, `secondary` for a
bystander alone and `noise` for no speech. Keep intervals within the recording and avoid
double-counting overlaps. The alternative Audacity file `call1.labels.txt` uses
tab-separated start, end and label columns. JSON takes precedence when both exist.

## Picker flags

```bash
VIBENCH_KRISP_OFFLINE=1 .venv/bin/python -m vibench pick \
  --input my_calls/ --scenario phone --budget-ms 100 \
  --telephony-check --monthly-hours 1000 \
  --compliance hipaa pci_dss --network us_hosted
```

For a shorter command, use
`VIBENCH_KRISP_OFFLINE=1 make pick INPUT=my_calls BUDGET=100 SCENARIO=phone`.
The Make target supplies a 100 ms budget by default. Direct CLI runs have no budget
unless you provide one.

| Flag | Meaning |
|---|---|
| `--input DIR` | Required for `pick`. Directory of recordings and optional sidecars. |
| `--scenario NAME` | Selects scoring weights. Choices are `any` (default), `phone`, `call_center` and `open_office`. It leaves the input audio unchanged. |
| `--budget-ms N` | Filters configurations by estimated isolation latency. Omit or use zero to disable the limit. |
| `--transcripts FILE` | JSON mapping of filenames or stems to transcript strings. |
| `--telephony-check` | Adds a separate pass through a simulated 8 kHz phone channel. This can double the audio submitted to a live API. |
| `--monthly-hours N` | Estimates capacity and cost for a nonnegative volume of audio. Zero hides this estimate. |
| `--compliance NAME ...` | Space-separated requirements from `hipaa`, `pci_dss`, `gdpr_eu_residency`, `zero_egress` and `soc2`. |
| `--network NAME` | Cloud latency profile. Defaults to `us_hosted`. Also accepts `india_to_us` and, after a successful probe, `measured`. |
| `--export-config PATH` | Copies a recommended plan to a YAML, JSON or Python file. See [export selection](#picker-outputs-and-exports). |

**Deployment flags are evaluated after processing.** Even `--compliance zero_egress` leaves
the configured provider selection intact. Disable live isolation before submitting audio
that must stay local.

## How the picker scores a run

The [scorer](../src/vibench/picker/scoring.py) ranks each option and placement together.
A higher score means a smaller weighted penalty among this run's eligible choices.
See [metric definitions](benchmark-reference.md#what-it-measures) for word error rate (WER),
real-time factor (RTF) and the duration used for each event rate.

1. **Pool measurements.** Rates use total events divided by the relevant total duration.
   WER uses the total reference word count. The picker takes the median per-file RTF.
2. **Check coverage.** The default `picker.partial_policy` of `exclude` requires success on
   every file. With `common`, the picker uses the intersection of files processed by all
   options that worked at least once. Inspect the resulting sample size.
3. **Apply the latency budget.** Exclude a known estimate above the limit. The estimate is
   configured algorithmic delay plus median RTF × 20 ms. Missing RTF contributes no
   additional time. An unknown delay can pass this filter. The estimate has no explicit
   network round trip.
4. **Select usable metrics.** Use only positively weighted metrics with finite values for
   every eligible configuration. Drop WER by default if any file needed a pseudo-reference.
   Exclusions and missing measurements appear in the run report.
5. **Normalize and rank.** For each retained metric, assign the lowest observed value 0
   and the highest 1. An equal value across all options gives zero penalty. Sort by
   descending score, then lower estimated latency and finally configuration ID.

```text
normalized = (value - minimum) / (maximum - minimum)    when maximum > minimum
score = 1 - sum(weight × normalized) / sum(weight)
```

### Scenario weights

The [default configuration](../configs/default.yaml) uses the following weights.

| Metric | `any` | `phone` | `call_center` | `open_office` |
|---|---:|---:|---:|---:|
| WER | 0.35 | 0.50 | 0.30 | 0.25 |
| Bystander words | 0.20 | 0.10 | 0.25 | 0.30 |
| False barge-ins | 0.15 | 0.10 | 0.20 | 0.20 |
| False triggers | 0.05 | 0.05 | 0.05 | 0.05 |
| Missed speech | 0.10 | 0.10 | 0.10 | 0.10 |
| Turn delay | 0.10 | 0.10 | 0.10 | 0.10 |
| RTF | 0.05 | 0.05 | 0.05 | 0.05 |

The formula divides by the sum of weights actually used. The optional short-turn loss
and silence hallucination weights default to zero. The default algorithmic delays are
0 ms for raw, 20 ms for RNNoise, 40 ms for DeepFilterNet3, 2,000 ms for noisereduce,
45 ms for Krisp API and 15 ms for published Krisp. These are planning inputs.

### How much evidence supports the result?

- **Missing transcript.** Whisper transcribes the original file to create a pseudo-reference.
  Agreement with that transcript favors raw audio. The picker displays pseudo-WER and
  drops WER across the ranking by default. `picker.score_pseudo_wer` can override this
  scoring rule. Deployment quality remains unmeasured whenever a pseudo-reference was used.
- **Missing labels.** Bystander and turn metrics need eligible labeled spans. With labels
  on only some files, these metrics can describe a subset. Without transcripts or labels,
  timing alone can decide the ranking. Supply both before drawing quality conclusions.
- **No eligible option or metric.** The picker saves the measurements and reasons,
  leaves the ranking without a winner and writes no pipeline. An explicit
  `--export-config` then returns an error after saving the run.
- **A score of 1.0.** A single eligible option, a tie across all metrics or the lowest
  value on each scored metric can yield 1.0. Scores depend on the comparison set.
  Compare WER, event counts, coverage and missed speech directly across runs.

### Diagnostics

| Check | How to read it |
|---|---|
| Onset loss | Extra attenuation in the first 150 ms relative to the rest of a target turn. Listen for missing syllables before increasing speech padding. |
| Short replies | Share of target turns of 1 second or less with no VAD overlap. Review turns such as “yes” or “no.” |
| Digital silence | Share of 20 ms frames at or below −80 dBFS RMS. An ungated transcription pass counts words during labeled noise. Test any suggested comfort noise or Whisper VAD change on a separate set. |
| VAD sweep | Replays turn detection across thresholds from 0.2 to 0.7 and the configured threshold. Default cost is missed-speech percentage plus five times false barge-ins/min. |
| Phone check | Simulates 300–3,400 Hz audio at 8 kHz with 8-bit μ-law quantization and returns it to 16 kHz. Published wideband outputs are excluded. Raw ranking first or beating the best isolated WER by more than the configured margin can trigger bypass advice. Check for pseudo-WER. |
| Listening comparison | The picker saves raw and processed streams. Word differences use the gated transcript for each compared placement. Playback can include sound outside the gate. |

## Deployment readiness

The [deployment assessment](../src/vibench/picker/enterprise.py) answers a separate
question from the weighted ranking. It evaluates configured cloud API, on-premises SDK
and local model deployments. A pipeline can rank first even when no deployment qualifies.

- **Quality** uses the best eligible placement for each option in a picker run. The full
  report uses the main benchmark's real recordings. Both the option and raw baseline need
  measured WER and false barge-ins. Fewer interruptions with equal or lower WER earns a
  pass. Fewer interruptions with higher WER earns a conditional verdict. An equal or
  higher interruption rate fails. Missing evidence is marked *not measured*.
- **Latency** adds algorithmic delay to local compute or cloud round-trip time. It shows
  median and 95th-percentile estimates against 300 and 500 ms voice-to-voice budgets.
  With defaults, an isolation stage using over 15% of the tighter budget at p95 is
  conditional and over 30% fails. A TCP connect probe estimates network delay only.
- **Scale and cost** estimates local streams per core from 70% target utilization divided
  by median RTF. Defaults include three times average concurrency at peak and 100,000
  and 1,000,000 audio minutes per month. The separate `--monthly-hours` estimate uses
  the requested volume. Treat CPU rates, provider prices and network profiles as
  assumptions in [picker_config.py](../src/vibench/picker_config.py).
- **Compliance, reliability and integration** use deployment metadata and the selected
  requirements. Review the reasoning, provider terms and actual data path independently.
  A scorecard pass covers only the configured rule.

A deployment recommendation requires pass or conditional quality and no failure on
latency or selected compliance requirements. Both Krisp deployments use the measured
Krisp option as a proxy. Check whether it came from published, cached or live output.
Validate the SDK separately on the target CPU.

### Narrowband and failover checks

[`make enterprise`](benchmark-reference.md#run-the-benchmark) compares unmodified wideband audio, isolation before the simulated
phone codec and isolation after the codec. Saved Krisp output covers only the wideband
and isolation-before-codec paths. It also injects outages and slow responses into a
cached replay, with RNNoise and raw passthrough as fallbacks. Missing primary recordings
are skipped.

The picker's optional `picker.resilience.enabled` wraps the live API with timeouts and a
circuit breaker. By default it tries DeepFilterNet3 and then raw on failure. The picker
excludes fallback audio from the primary measurement and cache.

## Picker outputs and exports

Each completed run has a directory under `outputs/picker/runs/<run-id>/` by default.

| Files | Purpose |
|---|---|
| `report.md`, `summary.csv`, `per_file.csv` | Human-readable findings, ranking and individual measurements |
| `audio/<stem>/<option>.wav`, `run.json` | Playback files and saved run data, including input names and transcript differences. The writer publishes `run.json` last. |
| `tradeoff.png`, `enterprise.png` | Charts when enough data is available |
| `telephony_summary.csv`, `vad_sweep.csv`, `costs.csv` | Optional checks when requested or supported by the data |
| `enterprise_latency.csv`, `enterprise_capacity.csv`, `enterprise_compliance.csv` | Planning assumptions and assessment results |
| `pipeline.yaml`, `pipeline.json`, `pipeline_example.py`, `pipecat_pipeline.py`, `livekit_agent.py` | Configurations and integration templates when a plan exists |

The web API removes temporary upload staging after the run. **The run directory and
[enhancement cache](benchmark-reference.md#cache-and-run-identity) retain audio.** Keep both private. `make clean` removes the default
picker run history and tool caches but leaves the audio cache under `data/`.

Use `--export-config outputs/pipeline.yaml` to write an additional copy. The exporter
accepts `.yaml`, `.yml`, `.json` and `.py`. Use `pipecat_pipeline.py` or `livekit_agent.py`
to select a framework. A generic Python name selects the plain sketch.

- **Pipecat.** `IsolationTap` sits after `transport.input()` and routes frames to VAD and
  STT. RNNoise and Krisp use `RNNoiseFilter` and `KrispVivaFilter`. The latter needs a
  local SDK, model and credentials. DeepFilterNet3 and noisereduce need a custom filter.
- **LiveKit Agents.** Room input can apply Krisp BVC or a custom processor. Split routing
  uses `IsolatedVAD`. VAD then isolate uses `stt_node`. Supply the custom `Isolator`
  where indicated, including for Krisp outside room input. Verify phone bypass routing
  explicitly in the host application.

The original template checks used pipecat-ai 1.18 and livekit-agents 1.9 with test audio.
The generated examples can contain pass-through placeholders. Confirm the implementation,
credentials, VAD settings and measured latency before deployment.
