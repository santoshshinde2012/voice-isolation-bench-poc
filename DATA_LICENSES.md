# Data and model licenses

This repository contains code only (MIT, see `LICENSE`). No third-party audio is included.
Everything below is downloaded to your machine by `make data` and stays in `data/`
(git-ignored).

| Source | Used for | License | Notes |
|---|---|---|---|
| Krisp Voice Isolation Benchmark Dataset (`Krisp-AI/VoiceIsolation-Benchmark-Dataset`) | Real recordings with a second voice, transcripts, segment labels | CC BY-NC 4.0 | Non-commercial. You download it; this repo does not include or redistribute it. Credit: Krisp Technologies, Inc. |
| Krisp processed outputs (`Krisp-AI/VoiceIsolation-Benchmark-Dataset-Processed`) | Reference arm (Krisp's own published output) | CC BY-NC 4.0 | Same terms as above. No Krisp model is run here. |
| LibriSpeech test-clean (via the Hugging Face datasets-server) | Clean speech for the controlled mixes | CC BY 4.0 | Panayotov et al. |
| MUSAN noise, Free Sound background recordings (files 0840, 0234, 0064; HF mirror `FluidInference/musan`) | Background noise for the controlled mixes | Public domain (per MUSAN's LICENSE file for that folder) | Snyder, Chen, Povey. |
| Roboto font | Chart text | Apache 2.0 | Downloaded only if not installed. |

Models: faster-whisper (MIT) with OpenAI Whisper weights (MIT), Silero VAD (MIT),
DeepFilterNet (MIT / Apache 2.0), RNNoise (BSD-3-Clause), noisereduce (MIT),
DNSMOS via speechmos (MIT). PESQ is not used (it is patent-licensed).

Audio samples written to `outputs/audio/` come only from our own controlled mixes, never from
the Krisp recordings, and are git-ignored.
