# Adding a commercial voice isolation API

Every isolation option is an `Enhancer` plugin (`src/vibench/enhancers/base.py`): it takes a
16 kHz mono clip and returns a cleaned clip of the same length. The Krisp adapter
(`src/vibench/enhancers/krisp_api.py`) is the reference for a cloud API:

- read the key from an environment variable named in config, never from a file in the repo;
- keep the key in a private attribute, mask it in `repr`, never log it;
- inject the network layer (an HTTP `post` callable, a WebSocket `connect` callable) so tests
  use fakes and no test makes a paid call;
- retry only errors the vendor marks as retryable, with backoff; raise one clear error type;
- set `warm_up=False` on the `OptionSpec` so the picker does not spend money on warm-up calls;
- add its algorithmic latency to `picker.algorithmic_latency_ms` with a source comment.

Then register it with `@ENHANCERS.register("<name>")`, add the module to `PLUGIN_MODULES` in
`src/vibench/factory.py`, and add an option for it in `build_options`
(`src/vibench/picker/factory.py`), enabled only when its key is set.

The notes below were checked on public pages in December 2026. They are starting points, not
code: nothing in this repo calls these services. Check current terms and prices before use,
and check each vendor's terms before sending third-party recordings (for example the
CC BY-NC Krisp set) to it.

## ElevenLabs Voice Isolator

- API: `POST https://api.elevenlabs.io/v1/audio-isolation`, multipart upload with an `audio`
  file field, `xi-api-key` header. Files up to 500 MB and 1 hour. Batch, not streaming.
- Docs: https://elevenlabs.io/docs/overview/capabilities/voice-isolator
- Pricing: https://elevenlabs.io/pricing/api
- Fit: offline file processing; latency budget does not apply to a batch upload, so set its
  latency to the measured round trip and treat it as an offline option.

## ai-coustics

- The hosted enhancement API was retired on March 31, 2026; the current product is an SDK
  that runs on your CPU with a license key.
- Docs: https://docs.ai-coustics.com/ and https://docs.ai-coustics.com/models/get-started/pricing
- Fit: a local enhancer plugin wrapping their SDK, similar to the DeepFilterNet plugin, with
  the license key read from an environment variable.

## NVIDIA Background Noise Removal (Maxine BNR)

- Hosted preview: gRPC at `grpc.nvcf.nvidia.com:443` with an NGC API key, using the client in
  https://github.com/NVIDIA-Maxine/nim-clients (16-bit mono WAV, up to 35 MB / 6 minutes).
  Self-hosting runs the NIM container on an NVIDIA GPU.
- Docs: https://build.nvidia.com/nvidia/bnr/api and https://build.nvidia.com/nvidia/bnr/deploy
- Fit: the preview is for evaluation; production use needs an NVIDIA AI Enterprise license.
