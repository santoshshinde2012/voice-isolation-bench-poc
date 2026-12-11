# Results report

Every number below comes from the result tables in outputs/results (built by the benchmark, the enterprise checks and the report step).

## Setup

- Machine: macOS-27.2.1-arm64-arm-64bit (arm64)
- Python 3.11.8; packages: faster-whisper 1.2.1, ctranslate2 4.9.2, torch 2.2.2, deepfilternet 0.5.6, pyrnnoise 0.4.6, noisereduce 3.0.3, silero-vad 6.3, speechmos 0.0.1.1, jiwer 4.0.0, pystoi 0.4.1
- Speech-to-text: faster-whisper `base.en`, CPU, int8, beam size 1, no VAD filter (unless stated)
- VAD: Silero, threshold 0.35, min silence 0.2s; barge-in needs 0.3s of speech
- Seed 1234

## Controlled set (our mixes)

24 LibriSpeech utterances, each mixed with MUSAN background noise or a second LibriSpeech speaker.

- Noise 20 dB: Raw: WER 4.9%, STOI 0.979, SI-SDR 20.0 dB, OVRL 3.08; RNNoise: WER 6.0%, STOI 0.968, SI-SDR 14.6 dB, OVRL 3.29; DeepFilterNet3: WER 5.8%, STOI 0.978, SI-SDR 18.6 dB, OVRL 3.40; noisereduce: WER 7.5%, STOI 0.915, SI-SDR 6.2 dB, OVRL 3.01; Krisp API VIVA-tel (live): WER 5.3%, STOI 0.983, SI-SDR 21.1 dB, OVRL 3.32
- Noise 10 dB: Raw: WER 5.3%, STOI 0.926, SI-SDR 10.0 dB, OVRL 2.52; RNNoise: WER 7.8%, STOI 0.940, SI-SDR 12.2 dB, OVRL 3.17; DeepFilterNet3: WER 6.7%, STOI 0.951, SI-SDR 15.0 dB, OVRL 3.32; noisereduce: WER 11.1%, STOI 0.885, SI-SDR 5.8 dB, OVRL 2.84; Krisp API VIVA-tel (live): WER 6.0%, STOI 0.948, SI-SDR 14.9 dB, OVRL 3.11
- Noise 5 dB: Raw: WER 6.7%, STOI 0.870, SI-SDR 5.0 dB, OVRL 2.03; RNNoise: WER 12.9%, STOI 0.913, SI-SDR 10.0 dB, OVRL 3.05; DeepFilterNet3: WER 8.4%, STOI 0.925, SI-SDR 12.9 dB, OVRL 3.23; noisereduce: WER 14.0%, STOI 0.848, SI-SDR 5.0 dB, OVRL 2.75; Krisp API VIVA-tel (live): WER 7.8%, STOI 0.910, SI-SDR 11.1 dB, OVRL 2.94
- Noise 0 dB: Raw: WER 16.6%, STOI 0.775, SI-SDR -0.0 dB, OVRL 1.55; RNNoise: WER 25.1%, STOI 0.847, SI-SDR 7.1 dB, OVRL 2.74; DeepFilterNet3: WER 20.6%, STOI 0.869, SI-SDR 10.2 dB, OVRL 3.04; noisereduce: WER 27.9%, STOI 0.774, SI-SDR 3.4 dB, OVRL 2.47; Krisp API VIVA-tel (live): WER 15.7%, STOI 0.837, SI-SDR 7.0 dB, OVRL 2.54
- Voice 10 dB: Raw: WER 10.0%, STOI 0.898, SI-SDR 10.0 dB, OVRL 2.87; RNNoise: WER 35.0%, STOI 0.828, SI-SDR 6.1 dB, OVRL 2.91; DeepFilterNet3: WER 14.2%, STOI 0.894, SI-SDR 9.9 dB, OVRL 3.08; noisereduce: WER 20.0%, STOI 0.839, SI-SDR 5.2 dB, OVRL 2.73; Krisp API VIVA-tel (live): WER 22.0%, STOI 0.916, SI-SDR 10.8 dB, OVRL 3.00
- Voice 5 dB: Raw: WER 24.8%, STOI 0.826, SI-SDR 5.0 dB, OVRL 2.75; RNNoise: WER 69.8%, STOI 0.720, SI-SDR 1.6 dB, OVRL 2.80; DeepFilterNet3: WER 58.5%, STOI 0.818, SI-SDR 5.3 dB, OVRL 3.04; noisereduce: WER 38.1%, STOI 0.760, SI-SDR 2.9 dB, OVRL 2.64; Krisp API VIVA-tel (live): WER 55.7%, STOI 0.846, SI-SDR 6.6 dB, OVRL 2.90
- Voice 0 dB: Raw: WER 82.9%, STOI 0.728, SI-SDR -0.0 dB, OVRL 2.72; RNNoise: WER 92.2%, STOI 0.592, SI-SDR -3.3 dB, OVRL 2.88; DeepFilterNet3: WER 91.8%, STOI 0.647, SI-SDR -1.8 dB, OVRL 2.99; noisereduce: WER 84.9%, STOI 0.647, SI-SDR -1.3 dB, OVRL 2.62; Krisp API VIVA-tel (live): WER 85.1%, STOI 0.669, SI-SDR -1.7 dB, OVRL 2.82

## Krisp real recordings (subset)

60 recordings (Work 20, Call center 20, Phone calls 20). Downloaded by the user under CC BY-NC 4.0; not included in this repo. 'Krisp VI 2.5 (published output)' is Krisp's own processed file for each recording. 'Krisp API VIVA-tel (live)' is the same recording sent through the live Krisp Voice Isolation API from this machine. Every arm is scored with the same tools.

- WER, Work: Raw 40.8% (bystander words/min 54.3, false barge-ins/min 3.43, OVRL 2.74); RNNoise 29.4% (bystander words/min 19.6, false barge-ins/min 1.99, OVRL 3.05); DeepFilterNet3 27.0% (bystander words/min 24.6, false barge-ins/min 2.10, OVRL 3.10); noisereduce 56.3% (bystander words/min 49.0, false barge-ins/min 3.09, OVRL 2.66); Krisp VI 2.5 (published output) 12.4% (bystander words/min 0.3, false barge-ins/min 0.66, OVRL 3.10); Krisp API VIVA-tel (live) 13.1% (bystander words/min 1.9, false barge-ins/min 0.55, OVRL 3.01)
- WER, Call center: Raw 23.9% (bystander words/min 34.8, false barge-ins/min 3.06, OVRL 2.94); RNNoise 20.2% (bystander words/min 16.5, false barge-ins/min 1.18, OVRL 3.16); DeepFilterNet3 22.0% (bystander words/min 13.7, false barge-ins/min 0.94, OVRL 3.16); noisereduce 23.6% (bystander words/min 15.9, false barge-ins/min 2.24, OVRL 2.75); Krisp VI 2.5 (published output) 15.4% (bystander words/min 0.8, false barge-ins/min 0.00, OVRL 3.22); Krisp API VIVA-tel (live) 12.6% (bystander words/min 0.7, false barge-ins/min 0.12, OVRL 3.14)
- WER, Phone calls: Raw 7.9% (bystander words/min 5.2, false barge-ins/min 10.41, OVRL 2.79); RNNoise 27.6% (bystander words/min 5.2, false barge-ins/min 0.00, OVRL 2.70); DeepFilterNet3 17.8% (bystander words/min 5.2, false barge-ins/min 5.20, OVRL 2.83); noisereduce 12.3% (bystander words/min 5.2, false barge-ins/min 10.41, OVRL 2.58); Krisp VI 2.5 (published output) 11.7% (bystander words/min 5.2, false barge-ins/min 0.00, OVRL 2.80); Krisp API VIVA-tel (live) 10.4% (bystander words/min 5.2, false barge-ins/min 0.00, OVRL 2.79)
- WER, All scenarios: Raw 24.8%; RNNoise 24.8%; DeepFilterNet3 22.4%; noisereduce 30.3%; Krisp VI 2.5 (published output) 13.6%; Krisp API VIVA-tel (live) 12.2%

## Speed

Median real-time factor (processing time divided by audio length, whole file, single process, model load excluded):

- DeepFilterNet3: 0.0638
- noisereduce: 0.0066
- RNNoise: 0.0733

Krisp's published outputs were not run here, so no speed is measured for them.

Krisp API (live): 228 files, 90.6 minutes of audio, median wall time / audio length 1.95. This is a network stream sent at real-time pace plus session setup (token, WebSocket, close), so it is not comparable with the CPU numbers above.

## Placement test: where should the isolator sit?

18 real recordings (Call center 6, Phone calls 6, Work 6). Speech-to-text hears the audio gated by the VAD. Four placements:

- no isolation: VAD and STT hear raw audio (the baseline)
- isolate then VAD: VAD and STT hear isolated audio
- VAD then isolate: VAD hears raw audio, STT hears isolated audio
- split path: VAD hears isolated audio, STT hears raw audio

Every isolated stream comes from the cache, so the split path cost no extra API time.

All scenarios:

- Raw, no isolation: WER 28.6%, false barge-ins/min 3.58, bystander words/min 54.3, missed target speech 5.9%, turn-start delay 85 ms
- RNNoise, isolate then VAD: WER 25.6%, false barge-ins/min 1.46, bystander words/min 20.5, missed target speech 12.4%, turn-start delay 144 ms
- RNNoise, VAD then isolate: WER 25.0%, false barge-ins/min 3.58, bystander words/min 19.5, missed target speech 5.9%, turn-start delay 85 ms
- RNNoise, split path: WER 24.7%, false barge-ins/min 1.46, bystander words/min 30.7, missed target speech 12.4%, turn-start delay 144 ms
- DeepFilterNet3, isolate then VAD: WER 24.0%, false barge-ins/min 1.79, bystander words/min 33.7, missed target speech 7.9%, turn-start delay 134 ms
- DeepFilterNet3, VAD then isolate: WER 25.5%, false barge-ins/min 3.58, bystander words/min 38.0, missed target speech 5.9%, turn-start delay 85 ms
- DeepFilterNet3, split path: WER 23.3%, false barge-ins/min 1.79, bystander words/min 34.8, missed target speech 7.9%, turn-start delay 134 ms
- noisereduce, isolate then VAD: WER 34.5%, false barge-ins/min 3.09, bystander words/min 40.2, missed target speech 10.1%, turn-start delay 129 ms
- noisereduce, VAD then isolate: WER 33.9%, false barge-ins/min 3.58, bystander words/min 54.8, missed target speech 5.9%, turn-start delay 85 ms
- noisereduce, split path: WER 27.1%, false barge-ins/min 3.09, bystander words/min 49.1, missed target speech 10.1%, turn-start delay 129 ms
- Krisp API VIVA-tel (live), isolate then VAD: WER 12.4%, false barge-ins/min 0.16, bystander words/min 0.7, missed target speech 7.5%, turn-start delay 113 ms
- Krisp API VIVA-tel (live), VAD then isolate: WER 12.0%, false barge-ins/min 3.58, bystander words/min 0.5, missed target speech 5.9%, turn-start delay 85 ms
- Krisp API VIVA-tel (live), split path: WER 11.8%, false barge-ins/min 0.16, bystander words/min 0.2, missed target speech 7.5%, turn-start delay 113 ms

Work:

- Raw, no isolation: WER 31.6%, false barge-ins/min 4.19, bystander words/min 39.8, missed target speech 2.5%, turn-start delay 27 ms
- RNNoise, isolate then VAD: WER 25.9%, false barge-ins/min 2.10, bystander words/min 25.8, missed target speech 5.0%, turn-start delay 94 ms
- RNNoise, VAD then isolate: WER 24.1%, false barge-ins/min 4.19, bystander words/min 25.1, missed target speech 2.5%, turn-start delay 27 ms
- RNNoise, split path: WER 18.4%, false barge-ins/min 2.10, bystander words/min 22.0, missed target speech 5.0%, turn-start delay 94 ms
- DeepFilterNet3, isolate then VAD: WER 28.6%, false barge-ins/min 2.79, bystander words/min 37.7, missed target speech 3.7%, turn-start delay 47 ms
- DeepFilterNet3, VAD then isolate: WER 34.2%, false barge-ins/min 4.19, bystander words/min 47.1, missed target speech 2.5%, turn-start delay 27 ms
- DeepFilterNet3, split path: WER 28.0%, false barge-ins/min 2.79, bystander words/min 36.3, missed target speech 3.7%, turn-start delay 47 ms
- noisereduce, isolate then VAD: WER 42.0%, false barge-ins/min 3.84, bystander words/min 50.6, missed target speech 5.0%, turn-start delay 50 ms
- noisereduce, VAD then isolate: WER 49.7%, false barge-ins/min 4.19, bystander words/min 61.1, missed target speech 2.5%, turn-start delay 27 ms
- noisereduce, split path: WER 30.9%, false barge-ins/min 3.84, bystander words/min 46.4, missed target speech 5.0%, turn-start delay 50 ms
- Krisp API VIVA-tel (live), isolate then VAD: WER 6.8%, false barge-ins/min 0.35, bystander words/min 0.7, missed target speech 3.6%, turn-start delay 86 ms
- Krisp API VIVA-tel (live), VAD then isolate: WER 6.8%, false barge-ins/min 4.19, bystander words/min 0.0, missed target speech 2.5%, turn-start delay 27 ms
- Krisp API VIVA-tel (live), split path: WER 7.3%, false barge-ins/min 0.35, bystander words/min 0.0, missed target speech 3.6%, turn-start delay 86 ms

Call center:

- Raw, no isolation: WER 38.0%, false barge-ins/min 2.56, bystander words/min 70.5, missed target speech 6.8%, turn-start delay 183 ms
- RNNoise, isolate then VAD: WER 22.6%, false barge-ins/min 0.96, bystander words/min 16.7, missed target speech 12.5%, turn-start delay 272 ms
- RNNoise, VAD then isolate: WER 22.1%, false barge-ins/min 2.56, bystander words/min 15.4, missed target speech 6.8%, turn-start delay 183 ms
- RNNoise, split path: WER 30.0%, false barge-ins/min 0.96, bystander words/min 40.4, missed target speech 12.5%, turn-start delay 272 ms
- DeepFilterNet3, isolate then VAD: WER 27.1%, false barge-ins/min 0.64, bystander words/min 31.7, missed target speech 9.5%, turn-start delay 296 ms
- DeepFilterNet3, VAD then isolate: WER 26.9%, false barge-ins/min 2.56, bystander words/min 31.7, missed target speech 6.8%, turn-start delay 183 ms
- DeepFilterNet3, split path: WER 28.9%, false barge-ins/min 0.64, bystander words/min 35.2, missed target speech 9.5%, turn-start delay 296 ms
- noisereduce, isolate then VAD: WER 40.7%, false barge-ins/min 1.92, bystander words/min 32.7, missed target speech 12.8%, turn-start delay 291 ms
- noisereduce, VAD then isolate: WER 35.9%, false barge-ins/min 2.56, bystander words/min 51.9, missed target speech 6.8%, turn-start delay 183 ms
- noisereduce, split path: WER 33.8%, false barge-ins/min 1.92, bystander words/min 54.1, missed target speech 12.8%, turn-start delay 291 ms
- Krisp API VIVA-tel (live), isolate then VAD: WER 17.0%, false barge-ins/min 0.00, bystander words/min 0.6, missed target speech 9.2%, turn-start delay 210 ms
- Krisp API VIVA-tel (live), VAD then isolate: WER 16.4%, false barge-ins/min 2.56, bystander words/min 1.0, missed target speech 6.8%, turn-start delay 183 ms
- Krisp API VIVA-tel (live), split path: WER 17.2%, false barge-ins/min 0.00, bystander words/min 0.3, missed target speech 9.2%, turn-start delay 210 ms

Phone calls:

- Raw, no isolation: WER 6.7%, false barge-ins/min 12.13, bystander words/min 0.0, missed target speech 9.8%, turn-start delay 44 ms
- RNNoise, isolate then VAD: WER 31.4%, false barge-ins/min 0.00, bystander words/min 0.0, missed target speech 24.5%, turn-start delay 65 ms
- RNNoise, VAD then isolate: WER 31.8%, false barge-ins/min 12.13, bystander words/min 0.0, missed target speech 9.8%, turn-start delay 44 ms
- RNNoise, split path: WER 21.2%, false barge-ins/min 0.00, bystander words/min 0.0, missed target speech 24.5%, turn-start delay 65 ms
- DeepFilterNet3, isolate then VAD: WER 12.7%, false barge-ins/min 6.06, bystander words/min 0.0, missed target speech 11.1%, turn-start delay 60 ms
- DeepFilterNet3, VAD then isolate: WER 13.1%, false barge-ins/min 12.13, bystander words/min 0.0, missed target speech 9.8%, turn-start delay 44 ms
- DeepFilterNet3, split path: WER 7.1%, false barge-ins/min 6.06, bystander words/min 0.0, missed target speech 11.1%, turn-start delay 60 ms
- noisereduce, isolate then VAD: WER 13.9%, false barge-ins/min 12.13, bystander words/min 0.0, missed target speech 12.8%, turn-start delay 46 ms
- noisereduce, VAD then isolate: WER 12.3%, false barge-ins/min 12.13, bystander words/min 0.0, missed target speech 9.8%, turn-start delay 44 ms
- noisereduce, split path: WER 9.6%, false barge-ins/min 12.13, bystander words/min 0.0, missed target speech 12.8%, turn-start delay 46 ms
- Krisp API VIVA-tel (live), isolate then VAD: WER 9.4%, false barge-ins/min 0.00, bystander words/min 0.0, missed target speech 10.2%, turn-start delay 44 ms
- Krisp API VIVA-tel (live), VAD then isolate: WER 8.9%, false barge-ins/min 12.13, bystander words/min 0.0, missed target speech 9.8%, turn-start delay 44 ms
- Krisp API VIVA-tel (live), split path: WER 6.0%, false barge-ins/min 0.00, bystander words/min 0.0, missed target speech 10.2%, turn-start delay 44 ms

## Streaming check: whole file versus chunk by chunk

18 real recordings. Offline numbers can hide what happens when a framework feeds a denoiser 200 ms at a time and the model's state restarts at every chunk. The fix, feeding 1 s of past audio before each chunk and keeping only the new part, is measured too. Edge jump compares the sample-to-sample jump at chunk edges with the jumps within 1 ms of them (about 1 means no clicks). The live Krisp API already streams in 30 ms frames with server-side state, so its cached output is its streaming result (no extra API time).

- RNNoise, whole file: WER 24.0%, edge jump 0.98, false barge-ins/min 1.46, bystander words/min 19.0
- RNNoise, chunked, state restarts: WER 31.4%, edge jump 2.47, false barge-ins/min 2.76, bystander words/min 48.1
- RNNoise, chunked with warm-up context: WER 31.2%, edge jump 1.12, false barge-ins/min 2.76, bystander words/min 43.1
- DeepFilterNet3, whole file: WER 30.1%, edge jump 0.96, false barge-ins/min 1.79, bystander words/min 35.9
- DeepFilterNet3, chunked, state restarts: WER 21.2%, edge jump 2.87, false barge-ins/min 1.63, bystander words/min 0.8
- DeepFilterNet3, chunked with warm-up context: WER 21.5%, edge jump 1.06, false barge-ins/min 1.63, bystander words/min 3.3
- noisereduce, whole file: WER 31.4%, edge jump 0.97, false barge-ins/min 3.09, bystander words/min 44.6
- noisereduce, chunked, state restarts: WER 27.9%, edge jump 0.98, false barge-ins/min 3.58, bystander words/min 51.4
- noisereduce, chunked with warm-up context: WER 27.0%, edge jump 1.27, false barge-ins/min 4.23, bystander words/min 40.8
- Krisp API VIVA-tel (live), native stream: WER 13.5%, edge jump 1.00, false barge-ins/min 0.16, bystander words/min 0.7

## Whisper on near-silence

Each input is 10 seconds with no speech. Any word is invented.

- digital_silence, Raw, vad_filter=False: 1 words ("you")
- digital_silence, Raw, vad_filter=True: 0 words
- digital_silence, DeepFilterNet3, vad_filter=False: 1 words ("you")
- digital_silence, DeepFilterNet3, vad_filter=True: 0 words
- digital_silence, noisereduce, vad_filter=False: 0 words
- digital_silence, noisereduce, vad_filter=True: 0 words
- white_noise_-60dBFS, Raw, vad_filter=False: 0 words
- white_noise_-60dBFS, Raw, vad_filter=True: 0 words
- white_noise_-60dBFS, DeepFilterNet3, vad_filter=False: 1 words ("You")
- white_noise_-60dBFS, DeepFilterNet3, vad_filter=True: 0 words
- white_noise_-60dBFS, noisereduce, vad_filter=False: 0 words
- white_noise_-60dBFS, noisereduce, vad_filter=True: 0 words
- white_noise_-50dBFS, Raw, vad_filter=False: 0 words
- white_noise_-50dBFS, Raw, vad_filter=True: 0 words
- white_noise_-50dBFS, DeepFilterNet3, vad_filter=False: 1 words ("you")
- white_noise_-50dBFS, DeepFilterNet3, vad_filter=True: 0 words
- white_noise_-50dBFS, noisereduce, vad_filter=False: 0 words
- white_noise_-50dBFS, noisereduce, vad_filter=True: 0 words
- noise_only_ambient1, Raw, vad_filter=False: 1 words ("You")
- noise_only_ambient1, Raw, vad_filter=True: 0 words
- noise_only_ambient1, DeepFilterNet3, vad_filter=False: 0 words
- noise_only_ambient1, DeepFilterNet3, vad_filter=True: 0 words
- noise_only_ambient1, noisereduce, vad_filter=False: 0 words
- noise_only_ambient1, noisereduce, vad_filter=True: 0 words
- noise_only_ambient2, Raw, vad_filter=False: 1 words ("You")
- noise_only_ambient2, Raw, vad_filter=True: 0 words
- noise_only_ambient2, DeepFilterNet3, vad_filter=False: 0 words
- noise_only_ambient2, DeepFilterNet3, vad_filter=True: 0 words
- noise_only_ambient2, noisereduce, vad_filter=False: 0 words
- noise_only_ambient2, noisereduce, vad_filter=True: 0 words
- noise_only_ambient3, Raw, vad_filter=False: 0 words
- noise_only_ambient3, Raw, vad_filter=True: 0 words
- noise_only_ambient3, DeepFilterNet3, vad_filter=False: 2 words ("Okay. Okay.")
- noise_only_ambient3, DeepFilterNet3, vad_filter=True: 2 words ("Okay. Okay.")
- noise_only_ambient3, noisereduce, vad_filter=False: 0 words
- noise_only_ambient3, noisereduce, vad_filter=True: 0 words
- digital_silence, RNNoise, vad_filter=False: 1 words ("you")
- digital_silence, RNNoise, vad_filter=True: 0 words
- white_noise_-60dBFS, RNNoise, vad_filter=False: 0 words
- white_noise_-60dBFS, RNNoise, vad_filter=True: 0 words
- white_noise_-50dBFS, RNNoise, vad_filter=False: 0 words
- white_noise_-50dBFS, RNNoise, vad_filter=True: 0 words
- noise_only_ambient1, RNNoise, vad_filter=False: 3 words ("Okay. Okay. Okay.")
- noise_only_ambient1, RNNoise, vad_filter=True: 0 words
- noise_only_ambient2, RNNoise, vad_filter=False: 1 words (".")
- noise_only_ambient2, RNNoise, vad_filter=True: 0 words
- noise_only_ambient3, RNNoise, vad_filter=False: 3 words ("Okay. Okay. Okay.")
- noise_only_ambient3, RNNoise, vad_filter=True: 0 words
- digital_silence, Krisp API VIVA-tel (live), vad_filter=False: 1 words ("you")
- digital_silence, Krisp API VIVA-tel (live), vad_filter=True: 0 words
- white_noise_-60dBFS, Krisp API VIVA-tel (live), vad_filter=False: 1 words ("You")
- white_noise_-60dBFS, Krisp API VIVA-tel (live), vad_filter=True: 0 words
- white_noise_-50dBFS, Krisp API VIVA-tel (live), vad_filter=False: 1 words ("You")
- white_noise_-50dBFS, Krisp API VIVA-tel (live), vad_filter=True: 0 words
- noise_only_ambient1, Krisp API VIVA-tel (live), vad_filter=False: 0 words
- noise_only_ambient1, Krisp API VIVA-tel (live), vad_filter=True: 0 words
- noise_only_ambient2, Krisp API VIVA-tel (live), vad_filter=False: 0 words
- noise_only_ambient2, Krisp API VIVA-tel (live), vad_filter=True: 0 words
- noise_only_ambient3, Krisp API VIVA-tel (live), vad_filter=False: 2 words ("Okay. Okay.")
- noise_only_ambient3, Krisp API VIVA-tel (live), vad_filter=True: 0 words

## 8 kHz narrowband telephony (PSTN / G.711)

12 real wideband recordings (work and call-center) sent through a simulated phone channel: 300 to 3400 Hz band, 8 kHz, 8-bit mu-law, back to 16 kHz. Isolation runs either on the server after the codec (a voice agent behind a SIP trunk) or on the caller's device before the codec (a softphone with on-device isolation). The Krisp arm reuses its saved live output, so only its on-device arm is measured.

![Narrowband check](charts/narrowband_check.png)

- Raw, 16 kHz wideband: WER 36.7%, false barge-ins/min 3.34, bystander words/min 51.8
- Raw, 8 kHz G.711, no isolation: WER 48.6%, false barge-ins/min 3.01, bystander words/min 73.5
- RNNoise, 16 kHz wideband: WER 21.4%, false barge-ins/min 1.50, bystander words/min 19.5
- RNNoise, 8 kHz, isolate on server (after codec): WER 58.4%, false barge-ins/min 1.84, bystander words/min 34.9
- RNNoise, 8 kHz, isolate on device (before codec): WER 37.7%, false barge-ins/min 1.67, bystander words/min 47.4
- DeepFilterNet3, 16 kHz wideband: WER 35.6%, false barge-ins/min 1.67, bystander words/min 36.9
- DeepFilterNet3, 8 kHz, isolate on server (after codec): WER 62.8%, false barge-ins/min 1.00, bystander words/min 3.8
- DeepFilterNet3, 8 kHz, isolate on device (before codec): WER 30.2%, false barge-ins/min 2.00, bystander words/min 32.9
- noisereduce, 16 kHz wideband: WER 37.6%, false barge-ins/min 2.84, bystander words/min 45.8
- noisereduce, 8 kHz, isolate on server (after codec): WER 80.4%, false barge-ins/min 1.67, bystander words/min 55.3
- noisereduce, 8 kHz, isolate on device (before codec): WER 45.0%, false barge-ins/min 2.34, bystander words/min 39.1
- Krisp API VIVA-tel (live), 16 kHz wideband: WER 13.0%, false barge-ins/min 0.17, bystander words/min 0.7
- Krisp API VIVA-tel (live), 8 kHz, isolate on device (before codec): WER 21.2%, false barge-ins/min 0.84, bystander words/min 1.8

Still needs live enterprise testing:

- Live SIP or PSTN trunks: jitter, packet loss and codec switching on real carriers.
- True acoustic echo and double-talk (agent audio leaking into the caller's microphone).
- The on-prem Krisp VIVA SDK binary on your own CPUs (needs an Enterprise license).
- Multi-accent and multilingual callers; this corpus is English only.
- Krisp server-side isolation on codec audio (needs new live API calls, kept at $0 here).

## Production reliability: failover drill

3 real recordings streamed in 200 ms frames through the circuit breaker. The primary tier replays the saved live Krisp output and is forced to fail: a hard outage over 35 to 60% of each call and a 450 ms stall every 40 calls (timeout 200 ms). The breaker opens after 3 failures in a row and probes again after 3 s of call time. Fallback: RNNoise with 500 ms warm-up context, then raw passthrough.

![Failover timeline](charts/resilience_failover.png)

- Frames in 1378, frames out 1378, dropped 0.
- Calls 1378, served by a fallback 376, timeouts 23, circuit opens 23, calls that skipped the dead tier 324.
- Per-frame latency through the wrapper: p95 46.7 ms (worst file).

- Raw (no isolation): WER 42.0%, false barge-ins/min 2.26, bystander words/min 84.3
- Krisp API, no faults: WER 14.1%, false barge-ins/min 0.75, bystander words/min 2.3
- Krisp API with faults + failover: WER 34.8%, false barge-ins/min 1.51, bystander words/min 68.5

## Enterprise readiness

Quality comes from the real recordings above; real-time factors from this machine; the network round trip to the Krisp API was probed from this machine (TCP connect only, no audio). Prices are public list prices; CPU price and the US-hosted round trip are labelled planning inputs.

![Latency budget](charts/enterprise_latency_budget.png)

### Scorecard

| Deployment | Quality | Latency | Scale and cost | Compliance | Reliability | Integration | Overall |
|---|---|---|---|---|---|---|---|
| Krisp Voice Isolation API (cloud) | Pass | Fail | Pass | Pass | Conditional | Pass | Fail |
| Krisp VIVA SDK (on-prem server) | Pass | Pass | Not measured | Pass | Pass | Pass | Not measured |
| DeepFilterNet3 (self-hosted) | Pass | Pass | Pass | Pass | Pass | Conditional | Conditional |
| RNNoise (self-hosted) | Pass | Pass | Pass | Pass | Pass | Conditional | Conditional |

### Latency budget (isolation stage only)

| Deployment | Frame + model ms | Compute p95 ms | Network p95 ms | Total p50 ms | Total p95 ms | Share of budgets (p95) | Verdict |
|---|---|---|---|---|---|---|---|
| Krisp Voice Isolation API (cloud), measured from this machine to streaming.krisp.ai | 45 | 0.0 | 286 | 297 | 331 | 110% of 300 ms, 66% of 500 ms | Fail |
| Krisp VIVA SDK (on-prem server) | 20 | 0.0 | 0 | 20 | 20 | 7% of 300 ms, 4% of 500 ms | Pass |
| DeepFilterNet3 (self-hosted) | 40 | 2.1 | 0 | 41 | 42 | 14% of 300 ms, 8% of 500 ms | Pass |
| RNNoise (self-hosted) | 20 | 1.9 | 0 | 21 | 22 | 7% of 300 ms, 4% of 500 ms | Pass |
| Krisp Voice Isolation API (cloud), agent hosted in a US region | 45 | 0.0 | 45 | 65 | 90 | 30% of 300 ms, 18% of 500 ms | Conditional |
| Krisp Voice Isolation API (cloud), agent hosted in India, API in the US | 45 | 0.0 | 300 | 275 | 345 | 115% of 300 ms, 69% of 500 ms | Fail |

### Capacity and unit economics (estimate)

![Capacity and cost](charts/enterprise_capacity_cost.png)

| Deployment | RTF p50 | Streams per core | Minutes/month | Peak streams | vCPU at peak | USD/month (est.) | Basis |
|---|---|---|---|---|---|---|---|
| Krisp Voice Isolation API (cloud) | n/a | n/a | 100,000 | 7 | n/a | 300 | list price $0.18/audio h; no CPU on your side |
| Krisp Voice Isolation API (cloud) | n/a | n/a | 1,000,000 | 68 | n/a | 2,000 | list price $0.12/audio h, $400 monthly minimum; no CPU on your side |
| Krisp VIVA SDK (on-prem server) | n/a | n/a | 100,000 | 7 | n/a | n/a | Enterprise plan, committed pricing agreed with Krisp |
| Krisp VIVA SDK (on-prem server) | n/a | n/a | 1,000,000 | 68 | n/a | n/a | Enterprise plan, committed pricing agreed with Krisp |
| DeepFilterNet3 (self-hosted) | 0.0638 | 11 | 100,000 | 7 | 0.6 | 20 | measured RTF; vCPU at $32.6/month |
| DeepFilterNet3 (self-hosted) | 0.0638 | 11 | 1,000,000 | 68 | 6.2 | 204 | measured RTF; vCPU at $32.6/month |
| RNNoise (self-hosted) | 0.0733 | 10 | 100,000 | 7 | 0.7 | 23 | measured RTF; vCPU at $32.6/month |
| RNNoise (self-hosted) | 0.0733 | 10 | 1,000,000 | 68 | 7.2 | 234 | measured RTF; vCPU at $32.6/month |

### Compliance and data residency gate

![Compliance gate](charts/enterprise_compliance.png)

| Deployment | HIPAA | PCI-DSS | GDPR / EU data residency | Air-gapped / zero audio egress | SOC 2 |
|---|---|---|---|---|---|
| Krisp Voice Isolation API (cloud) | Conditional: audio leaves your network; sign a BAA (Enterprise plan) | Conditional: vendor joins PCI scope; get its attestation in contract | Fail: processed in US (Krisp cloud); no in-region option documented | Fail: streams call audio to a cloud endpoint | Pass: vendor SOC 2 Type II report in its Trust Center |
| Krisp VIVA SDK (on-prem server) | Pass: audio stays in your environment | Pass: spoken card data never leaves your PCI scope | Pass: processed in your premises | Conditional: no audio egress, but license verification uses the network | Pass: vendor SOC 2 Type II report in its Trust Center |
| DeepFilterNet3 (self-hosted) | Pass: audio stays in your environment | Pass: spoken card data never leaves your PCI scope | Pass: processed in your premises | Pass: runs fully offline | Pass: covered by your own controls (no vendor) |
| RNNoise (self-hosted) | Pass: audio stays in your environment | Pass: spoken card data never leaves your PCI scope | Pass: processed in your premises | Pass: runs fully offline | Pass: covered by your own controls (no vendor) |

### Which deployment for which requirement

| Requirement | Recommended |
|---|---|
| No compliance constraint | Krisp VIVA SDK (on-prem server). Ruled out: Krisp Voice Isolation API (cloud) (latency). |
| HIPAA | Krisp VIVA SDK (on-prem server). Ruled out: Krisp Voice Isolation API (cloud) (latency). |
| PCI-DSS | Krisp VIVA SDK (on-prem server). Ruled out: Krisp Voice Isolation API (cloud) (latency). |
| GDPR / EU data residency | Krisp VIVA SDK (on-prem server). Ruled out: Krisp Voice Isolation API (cloud) (compliance, latency). |
| Air-gapped / zero audio egress | DeepFilterNet3 (self-hosted). Ruled out: Krisp Voice Isolation API (cloud) (compliance, latency). |

### Assumptions and sources

- Network: Measured from this machine to streaming.krisp.ai, RTT p50 252.386 ms / p95 286.321 ms (TCP connect time, 15 samples, no audio sent).
- Compute latency = real-time factor x 20 ms frame (offline RTF, this machine).
- Capacity: 70% target CPU utilization, peak factor 3; vCPU assumption: about $0.0446 per vCPU hour on demand x 730 h.
- Cloud prices are public list prices; SDK pricing is an Enterprise quote, not shown.
- Source: https://developers-docs.krisp.ai/docs/realtime-api-overview
- Source: https://developers-docs.krisp.ai/docs/sdk-or-api
- Source: https://developers-docs.krisp.ai/docs/security
- Source: https://developers-docs.krisp.ai/docs/voice-isolation
- Source: https://krisp.ai/pricing/
- Source: https://krisp.ai/security/

## Files

- Per-file results: `outputs/results/*.csv`
- Summaries: `outputs/summary/*.csv`
- Charts: `outputs/charts/*.png`
- Audio samples (our mixes only, not committed): 24 files in `outputs/audio/`

## Limits

- Small subset; differences of a point or two of WER may be noise.
- One speech-to-text model (faster-whisper base.en). Absolute WER is not comparable with other published numbers that use other engines or text normalizers; compare options within this report.
- DNSMOS here is Microsoft's DNSMOS P.835, not other MOS predictors.
- Real-time factor is whole-file, offline processing on one laptop, not streaming latency.
- The live Krisp API arm depends on the network path from this machine, the model the API serves on the day of the run, and the account's session limits.
- The VAD simulator treats every non-target stretch as time when the agent is speaking.
- The split path is scored offline on time-aligned streams. In a live pipeline the isolated stream can lag the raw one by the isolator's frame delay, so the VAD decision can arrive a few tens of milliseconds late.
- The streaming check restarts each local model per chunk by running it on the chunk alone. Real streaming builds that carry model state across frames sit between the chunked and whole-file numbers.
