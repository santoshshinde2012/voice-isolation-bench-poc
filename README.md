# voice-isolation-bench-poc

A small, offline benchmark that answers one practical question: if you put a noise or voice
isolation step in front of speech-to-text and voice activity detection (VAD), does it help, by
how much, and what does it cost?

Everything runs on a laptop CPU. No API keys. Same audio, same speech-to-text engine, same
metrics for every option; only the isolation step changes.

## What it compares

- **Raw**: no processing (the baseline)
- **RNNoise**: Xiph's classic small recurrent denoiser
- **DeepFilterNet3**: an open real-time speech enhancement model
- **noisereduce**: spectral gating, no neural network
- **Krisp VI 2.5 (published output)**: a reference arm. No Krisp model runs here. We score the
  processed files Krisp published for its own benchmark, with the same tools as everything else.

## What it measures

- **Word error rate (WER)** with faster-whisper (`base.en`, CPU). Corpus-level: all errors
  divided by all reference words.
- **Bystander words**: words the engine wrote while only a second voice (or only noise) was
  audible. The right answer there is nothing, so every word is a mistake.
- **DNSMOS P.835** (SIG, BAK, OVRL): Microsoft's reference-free quality predictor, 1 to 5.
- **STOI and SI-SDR** on our controlled mixes, where the clean speech is known.
- **Real-time factor**: processing time divided by audio length.
- **Voice agent front end** (offline): Silero VAD plus a small barge-in state machine, giving
  false triggers, misses, turn-start delay and false barge-ins. Also an order test (isolate
  then VAD, versus VAD then isolate) and a check of what Whisper writes on near-silence.

## Two audio sets

1. **Controlled mixes (built by the code).** LibriSpeech test-clean utterances mixed with
   MUSAN background noise at several signal-to-noise ratios, plus a second LibriSpeech speaker
   at several levels. Seeded, so everyone gets the same audio.
2. **Real recordings.** A subset of the Krisp Voice Isolation Benchmark Dataset (real rooms,
   real headsets, a real second voice, human transcripts and segment labels). **This data is
   CC BY-NC 4.0. It is downloaded by you, to your machine, and is not included in or
   redistributed by this repository.** See `DATA_LICENSES.md`.

## How to run

Requirements: macOS or Linux, Python 3.11, [uv](https://github.com/astral-sh/uv), about 2 GB
of free disk.

```bash
make setup      # create .venv and install pinned dependencies
make check      # ruff, mypy, pytest
make data       # download and build both audio sets (resumable)
make run        # run the benchmark (resumable; rerun to continue)
make report     # summaries, charts and outputs/report.md
```

All settings live in `configs/default.yaml` (sizes, SNR levels, model size, VAD thresholds,
seeds). Use `--config` or `make run CONFIG=path.yaml` for another file.

Outputs:

- `outputs/results/*.csv`: one row per file and option
- `outputs/summary/*.csv`: aggregated numbers
- `outputs/charts/*.png`: charts (white background, Roboto)
- `outputs/report.md`: the generated report
- `outputs/audio/`: short listening samples from our own mixes only (git-ignored)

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
                                pipeline.py (BenchmarkRunner) ──> results.py (CSV sink)
                                                     │
                                report/aggregate.py ──> report/charts.py ──> report/build.py
```

- Each component type is a small `Protocol` (`Enhancer`, `Dataset`, `Transcriber`, `Metric`,
  `FrameVAD`) with a `Registry`. The runner only knows the protocols; concrete classes are
  injected by `factory.py`.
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
    general = True          # can process any audio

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
   transcript diff, and writes `report.md`, `tradeoff.png`, CSVs, a pipeline config and the
   processed audio to
   `outputs/picker/runs/<run id>/` (kept out of git).

**Use it**

```bash
make setup                                   # includes gradio and websockets
.venv/bin/python -m vibench pick --input my_calls/ --budget-ms 100 --scenario call_center
.venv/bin/python -m vibench app              # http://127.0.0.1:7861
```

`--transcripts refs.json` (file name to text) and `--scenario any|phone|call_center|open_office`
are optional. In the app, `?run=<run id>` opens a saved run.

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
| Integration config (`--export-config`) | Writes a copy-ready YAML, JSON or Python pipeline for the recommended setup. |
| Transcript diff | Plays raw, winner and runner-up side by side and marks missing, wrong, bystander and hallucinated words. |

Demo presets in the app: **Mixed demo**, **Krisp only** and **Telephony check (8 kHz)**. The telephony preset builds short synthetic calls from local LibriSpeech files on first use. Nothing in `data/` is committed.

```bash
vibench pick --input data/my_calls --scenario phone --budget-ms 100 \
  --telephony-check --monthly-hours 1000 --export-config outputs/pipeline.yaml
vibench app --port 7861
```

Each run folder also holds `tradeoff.png`, `telephony_summary.csv`, `vad_sweep.csv`, `costs.csv`, `pipeline.yaml`, `pipeline.json` and `pipeline_example.py`.

`--monthly-hours` and the cost table use list prices from `configs/default.yaml` and a
configurable peak factor. They are estimates, not quotes.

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
- **Live check (Dec 2026, from one location in India, about 23 s of audio):** token exchange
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
src/vibench/picker/snippets.py        copy-ready YAML, JSON and Python pipeline config
src/vibench/picker/diff.py            transcript word diff (missing, wrong, bystander)
src/vibench/picker/charts.py          trade-off chart PNG
src/vibench/picker/demo.py            demo presets (mixed, Krisp only, telephony)
src/vibench/picker/report.py          report.md, CSVs, run.json, playback audio
src/vibench/picker/service.py         use-case layer shared by CLI and app
src/vibench/picker/factory.py         composition root (options, models, dataset)
src/vibench/app/gradio_app.py         the web UI
```

## Results summary

Run on an Apple M1 Pro (macOS 27.2.1) with faster-whisper `base.en` (CPU, int8, beam 1).
Full tables, charts and limits are in `outputs/report.md`, `outputs/summary/` and `outputs/charts/`.
This is a small subset (24 utterances per controlled condition, 20 Krisp recordings per scenario,
18 recordings in the order test), so differences of a point or two of WER may be noise.

**Controlled mixes, corpus WER (%)**

| Condition | Raw | RNNoise | DeepFilterNet3 | noisereduce |
|---|---|---|---|---|
| Noise 20 dB | 4.9 | 6.0 | 5.8 | 7.5 |
| Noise 10 dB | 5.3 | 7.8 | 6.7 | 11.1 |
| Noise 5 dB | 6.7 | 12.9 | 8.4 | 14.0 |
| Noise 0 dB | 16.6 | 25.1 | 20.6 | 27.9 |
| Second speaker 10 dB | 10.0 | 35.0 | 14.2 | 20.0 |
| Second speaker 5 dB | 24.8 | 69.8 | 58.5 | 38.1 |
| Second speaker 0 dB | 82.9 | 92.2 | 91.8 | 84.9 |

Raw audio had the lowest WER in every controlled condition. The suppressors did improve how the
audio measures and sounds at low SNR: at noise 0 dB, DeepFilterNet3 raised STOI from 0.775 to 0.869
and DNSMOS OVRL from 1.55 to 3.04. With a second speaker, every suppressor made WER worse.

**Krisp real recordings, corpus WER (%)**

| Scenario | Raw | RNNoise | DeepFilterNet3 | noisereduce | Krisp VI 2.5 (published output) |
|---|---|---|---|---|---|
| Work | 40.8 | 29.4 | 27.0 | 56.3 | 12.4 |
| Call center | 23.9 | 20.2 | 22.0 | 23.6 | 15.4 |
| Phone calls | 7.9 | 27.6 | 17.8 | 12.3 | 11.7 |
| All | 24.8 | 24.8 | 22.4 | 30.3 | 13.6 |

On Work and Call center, isolation helped: every voice isolation option except noisereduce lowered
WER, and Krisp's published output was best. Bystander words per minute on Work fell from 54.3 (raw)
to 19.6 (RNNoise), 24.6 (DeepFilterNet3) and 0.3 (Krisp). On Phone calls, raw had the lowest WER
(7.9%), and RNNoise raised it to 27.6%.

**Speed:** median real-time factor noisereduce 0.0066, DeepFilterNet3 0.0638, RNNoise 0.0733.

**Order test (18 recordings):** running the VAD on isolated audio ("isolate, then VAD") instead of
raw audio ("VAD, then isolate") cut false triggers per minute from 12.03 to 6.50 (DeepFilterNet3)
and 7.32 (RNNoise), and false barge-ins per minute from 3.58 to 1.79 and 1.46. The cost was more
missed target speech (5.9% to 7.9% and 12.4%) and a longer turn-start delay (85 ms to 134 ms and
144 ms). WER changed little. For noisereduce, isolating before the VAD did not reduce false
triggers (12.52 per minute).

**Whisper on near-silence (10 s clips with no speech):** without Whisper's VAD filter, it wrote
invented words on some clips, for example "you" on digital silence (raw, RNNoise, DeepFilterNet3)
and "Okay." on ambient-noise clips (RNNoise, DeepFilterNet3). With the VAD filter on, every clip
gave 0 words except one: DeepFilterNet3 on ambient noise 3 still gave "Okay. Okay."
