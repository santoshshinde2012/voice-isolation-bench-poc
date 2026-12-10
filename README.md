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

