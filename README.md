# voice-isolation-bench-poc

**Test before you buy.** Voice isolation services promise cleaner audio for your voice agent,
but they cost money and can also hurt: some options made transcripts worse in our tests. This
project lets you check, on your own recordings, whether an isolation step helps, by how much,
where to put it, and what it costs, before you pay for anything.

It has two parts:

1. **A benchmark** that scores the same audio through several isolation options and one
   speech-to-text engine, so the only thing that changes is the isolation step.
2. **A picker** (`vibench pick` and a small web app) that takes a few of your own recordings
   and tells you which option and which placement to use, with the reasons in plain words.

Everything runs on a laptop CPU. The only paid piece is optional: add a Krisp API key to also
test the live Krisp service. Without a key, everything else still runs.

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-santoshshin-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/santoshshin)
If this saved you time or money, you can [buy me a coffee](https://buymeacoffee.com/santoshshin).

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
make setup      # create .venv, install pinned dependencies, copy .env.example to .env
make check      # ruff, mypy, pytest
make data       # download and build both audio sets (resumable)
make bench      # run the benchmark (resumable; rerun to continue)
make report     # summaries, charts and outputs/report.md
make app        # picker web app on http://127.0.0.1:7861
make pick INPUT=my_calls BUDGET=100 SCENARIO=phone   # picker on your own recordings
make help       # every target
```

**Quickstart for the Krisp API (optional).** Put your key in `.env` (copy `.env.example`):
`KRISP_API_KEY=...`. `vibench` loads the `.env` in the project folder at startup. A variable
that is already set in your shell wins over `.env`. `.env` is git-ignored; never commit it.
Without a key the live Krisp arm is skipped and the rest of the benchmark runs as usual.
A full live pass over this benchmark streams about 1.5 hours of audio, which is about
$0.27 at Krisp's $0.18 per hour list price (a free credit covers it; check your plan).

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
18 recordings in the order test), so differences of a point or two of WER may be noise. The live
Krisp API arm (VIVA-tel model, 100% suppression) was run in Dec 2026 from one location in India.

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

**Order test (18 recordings):** running the VAD on isolated audio ("isolate, then VAD") instead
of raw audio ("VAD, then isolate") cut false triggers per minute from 12.03 to 6.50
(DeepFilterNet3) and 7.32 (RNNoise), and false barge-ins per minute from 3.58 to 1.79 and 1.46.
The cost was more missed target speech (5.9% to 7.9% and 12.4%) and a longer turn-start delay
(85 ms to 134 ms and 144 ms). With the live Krisp API the same switch cut false triggers per
minute from 12.03 to 0.16 and false barge-ins from 3.58 to 0.16, at 7.5% missed target speech and
a 113 ms turn-start delay, with WER staying near 12%.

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
