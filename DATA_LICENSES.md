# Data and model licenses

[Documentation](docs/index.md) · [Benchmark methods](docs/benchmark-reference.md) · [Data storage](docs/configuration.md#local-data-and-retention)

The [MIT license](LICENSE) covers the code. The repository includes a
[results report](outputs/report.md), summary tables, charts and a [saved demo](web/public/demo/).
The demo uses synthetic tones for playback and separate illustrative transcripts.
The [walkthrough](docs/assets/e2e-walkthrough.mp4) and [GIF](docs/assets/live-test-bench-demo.gif)
show the local workspace without an audio track.

## Benchmark recordings

`make data` prepares third-party audio under the ignored `data/` directory. The repository
excludes those recordings and the downloaded Krisp outputs.

### Krisp benchmark and processed outputs

**Both datasets are CC BY-NC 4.0, for non-commercial use.** Credit Krisp Technologies, Inc.

- `Krisp-AI/VoiceIsolation-Benchmark-Dataset` supplies real recordings with a second
  voice, transcripts and segment labels.
- `Krisp-AI/VoiceIsolation-Benchmark-Dataset-Processed` supplies the published
  reference output. The benchmark reads it directly without running a Krisp model.

### Controlled mixes

- **LibriSpeech test-clean** supplies clean speech through the Hugging Face datasets
  server. The license is CC BY 4.0. Credit Panayotov et al.
- **MUSAN noise** supplies Free Sound background recordings 0840, 0234 and 0064
  through the `FluidInference/musan` mirror. The MUSAN license file for that folder
  identifies them as public domain. Credit Snyder, Chen and Povey.

## Models and chart font

Model weights and fonts can download separately on first use.

| Component | License |
|---|---|
| faster-whisper and OpenAI Whisper weights | MIT |
| Silero VAD | MIT |
| DeepFilterNet | MIT / Apache 2.0 |
| RNNoise | BSD-3-Clause |
| noisereduce | MIT |
| DNSMOS via speechmos | MIT |
| Roboto for chart text, downloaded if missing | Apache 2.0 |

The benchmark excludes PESQ, which is patent-licensed.

## Generated files

Report audio samples in `outputs/audio/` come from the controlled mixes and are git-ignored.
Keep [picker runs](docs/picker.md#picker-outputs-and-exports), processed audio caches
and call records private. They can contain speech, transcripts and filenames from your
own inputs.
