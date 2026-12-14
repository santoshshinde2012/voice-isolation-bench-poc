# Voice Isolation Bench

Compare how background voices affect a voice agent. Measure **transcription errors,
false interruptions and delay** on the same recordings, then try the audio routes in a browser call.

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![TypeScript and React](https://img.shields.io/badge/TypeScript-React-3178C6?logo=typescript&logoColor=white)](web/)
[![MIT license](https://img.shields.io/badge/License-MIT-2EA44F)](LICENSE)

[Quick start](#quick-start) · [Documentation](docs/index.md) · [Results](#what-the-benchmark-found) · [Paid services](#paid-services) · [Development](#development)

[![Play the walkthrough of Voice Isolation Picker. The preview shows a saved benchmark and its four key measurements.](docs/assets/workspace.png)](docs/assets/e2e-walkthrough.mp4)

[Watch the walkthrough · 1 min 14 s](docs/assets/e2e-walkthrough.mp4) · [Open the 30-second GIF](docs/assets/live-test-bench-demo.gif) · [Read the study](docs/results.md)

The silent walkthrough includes chapters and optional English captions. It shows a saved
example and a scripted call. The playback clips use synthetic tones, and the transcript
illustrates recognition errors separately.

## Quick start

**No API keys, microphone or benchmark datasets are needed for the demo.** On macOS or Linux,
install [uv](https://github.com/astral-sh/uv), GNU Make and Node.js 22.14 or newer with npm.
Run these commands from a fresh checkout. The setup target uses Python 3.11.

```bash
make setup
VIBENCH_KRISP_OFFLINE=1 make app
```

Open [Voice Isolation Picker](http://127.0.0.1:7861).

1. Select **View results** and open **Audio routing**. On the split path, the detector
   hears isolated audio and speech recognition receives the original speech.
2. In **Listen**, look for bystander words. In **Details**, compare interruptions and delay.
3. In **Live test**, scroll to **Demo call** and select **Play demo call**. Open **Calls** to read the notes.

[Follow the guided example](docs/index.md) or [preview the sample without Python](docs/index.md#preview-without-python).

## Test your own recordings

Choose **New benchmark** and add WAV, FLAC, OGG or MP3 files. Leave **Include Krisp**
off for local processing. Add [target transcripts and speaker intervals](docs/picker.md#recordings-and-labels)
so the picker can measure recognition errors and interruptions. With neither, timing alone
can decide the ranking.

To compare phone recordings in `my_calls/` with a 100 ms latency budget, use the CLI.

```bash
VIBENCH_KRISP_OFFLINE=1 make pick INPUT=./my_calls BUDGET=100 SCENARIO=phone
```

Review the [saved report, audio and pipeline settings](docs/picker.md#picker-outputs-and-exports)
in **Downloads** or under `outputs/picker/runs/`. Keep these files private.

## What the benchmark found

On [60 recordings](outputs/summary/krisp_wer.csv), Krisp Cloud reduced pooled word error
rate (WER) from **24.8% to 12.2%**. On the 20 phone calls alone, raw audio performed
better at **7.9% WER** compared with **10.4%** for Krisp Cloud.

A separate [18-recording placement test](outputs/summary/order_test.csv) used voice
activity detection to select speech before transcription. The split path reduced
interruptions, but it missed more speech and detected turns later.

| Measurement | Raw | Krisp split path |
|---|---:|---:|
| Word error rate | 28.6% | 11.8% |
| False interruptions per eligible minute of non-target audio | 3.58 | 0.16 |
| Missed target speech | 5.9% | 7.5% |
| Mean turn-start delay | 85 ms | 113 ms |

The two tests used different recordings and speech processing. Compare routes within
each test. See the [study limits](docs/results.md#limits) and [full report](outputs/report.md).

### Reproduce the study

Follow the [benchmark instructions](docs/benchmark-reference.md#run-the-benchmark) to prepare
datasets, run the methods and generate a report. A fresh checkout lacks the private API
cache used for the paid rows. **Generating a report replaces tracked results by default.**

## Paid services

- **File processing** can send uncached audio to Krisp when a key is configured.
  The CLI uses configured options. The web picker requires **Include Krisp**.
- **Browser calls** use OpenAI. Isolated and split routes also require Krisp Cloud or licensed local VIVA.
- **Inbound phone calls** also use Twilio and require a public HTTPS endpoint.

**`VIBENCH_KRISP_OFFLINE=1` applies only to Krisp replay in file benchmarks and the picker.**
Live workers can still incur charges. Review [credentials, network access and data storage](docs/configuration.md)
before processing private recordings.

## Development

```bash
make check
make docs
```

The first command runs Ruff, strict mypy and pytest. The second builds the documentation
and checks links and examples. Run `make docs-serve` for a [searchable local preview](http://127.0.0.1:8010).
The [verification guide](docs/verification.md) includes frontend, browser, worker and paid tests.

## Documentation

| Goal | Guide |
|---|---|
| Run your first comparison | [Getting started](docs/index.md) · [Picker reference](docs/picker.md) |
| Understand the evidence | [Methods](docs/benchmark-reference.md) · [Results and limits](docs/results.md) |
| Test a conversation | [Browser voice agent](docs/live-agent.md) · [Inbound phone agent](docs/phone-agent.md) |
| Extend the project | [Architecture and SOLID review](docs/architecture-review.md) · [Add a widget](docs/architecture-review.md#add-a-result-widget) · [Add a provider](docs/commercial-apis.md) |
| Check a change | [Verification](docs/verification.md) · [Documentation checks](docs/verification.md#documentation) |

## License and support

The [MIT license](LICENSE) covers the code. The Krisp Voice Isolation Benchmark Dataset
and published processed outputs are **CC BY-NC 4.0, for non-commercial use**.
Credit Krisp Technologies, Inc. See [data and model licenses](DATA_LICENSES.md).

If this project helped you, you can [buy me a coffee](https://buymeacoffee.com/santoshshin).
