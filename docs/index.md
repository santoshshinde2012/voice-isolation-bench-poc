# Voice Isolation Bench

A TV in the background can make a voice agent stop mid-sentence. Filtering the call
can prevent that interruption, but filtering the caller’s words can also change
the transcript. Use the saved example to see what happens when the detector and
the recognizer get different audio.

[![The saved example in Voice Isolation Picker with a View results button and four measurements. Play the walkthrough.](assets/workspace.png)](assets/e2e-walkthrough.mp4)

[Watch the 74-second walkthrough](assets/e2e-walkthrough.mp4) · [Open the 30-second GIF](assets/live-test-bench-demo.gif) · [Read the measured results](results.md)

The walkthrough is silent with optional English captions. The example uses synthetic
playback tones and a separate sample transcript. The scripted call needs no microphone
or provider keys.

## Quick start

Use macOS or Linux with [uv](https://github.com/astral-sh/uv), GNU Make, Node.js
22.14 or newer and npm. From the repository root on a fresh checkout, run the
following commands.

```bash
make setup
VIBENCH_KRISP_OFFLINE=1 make app
```

The first command creates a Python 3.11 environment and installs dependencies.
The second builds the web app and starts the local API. Leave that terminal running.
Open [the workspace](http://127.0.0.1:7861). You should see **Benchmarks** and
**Krisp voice isolation demo** on a fresh installation.

If the port is busy, run `VIBENCH_KRISP_OFFLINE=1 make app PORT=7870` and open
[the alternate address](http://127.0.0.1:7870). To stop the server, press
**Ctrl+C** in its terminal.

## Follow the split path

1. **Trace the audio.** Select **View results**, then **Audio routing**. The detector
   uses isolated audio to decide when someone speaks. Those timestamps select
   the original speech for transcription.
2. **Read the transcript.** Open **Listen**. Find the words marked as bystander
   speech. The same words can still come through if two voices overlap.
3. **Check the trade-off.** Open **Details** and compare the raw and recommended
   points. Check word errors, interruptions and delay together. A low interruption
   rate can also mean the detector missed the caller.
4. **Check deployment.** Under **Deployment planning**, open **Deployment readiness**.
   Review the latency budget and the network profile. The ranking and deployment
   checks answer different questions.
5. **Find the evidence.** Open **Downloads** for the report and supporting files.
   For the measured study, use the [recordings and placement results](results.md#placement-test).

## Try a scripted call

Open **Live test**, scroll to **Demo call**, select **Raw audio**, then **Play demo call**.
When the call finishes, review the action items in **Calls**. Play the same script on
**Krisp split path** and compare the interruption and bystander counters.

The demo uses a local script. Starting a microphone call requires a separate
[voice worker](live-agent.md#make-a-microphone-call) and can incur charges.

## Preview without Python

For a read-only version of the saved benchmark, run these commands from the
repository root with Node.js and npm.

```bash
(cd web && npm ci && npm run build:static && npm run preview)
```

Open [the static preview](http://127.0.0.1:4173). Uploads, **Live test** and **Calls**
require the local API. Both builds use `web/dist`. Stop the preview and repeat the
[quick start](#quick-start) app command to switch back.

## Choose your next task

| Task | Start here |
|---|---|
| Compare your own calls | [Prepare files and labels](picker.md#recordings-and-labels) · [Interpret a ranking](picker.md#how-the-picker-scores-a-run) |
| Reproduce the study | [Benchmark methods](benchmark-reference.md) · [Results and limits](results.md) |
| Connect a provider | [Costs and privacy](configuration.md) · [Browser](live-agent.md) · [Phone](phone-agent.md) |
| Extend the workspace | [Architecture and widgets](architecture-review.md) · [Provider adapters](commercial-apis.md) |
| Verify a change | [Automated tests and live checks](verification.md) · [Documentation checks](verification.md#documentation) |
