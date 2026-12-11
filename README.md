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
