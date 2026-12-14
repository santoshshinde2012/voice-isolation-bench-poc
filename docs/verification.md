# Verification

[Documentation](index.md) · [Benchmark methods](benchmark-reference.md) · [Architecture review](architecture-review.md)

Run commands from the repository root. **The automated suites and builds require no
provider keys and make no billable API calls.** Installing dependencies, Chromium,
datasets or model weights can require network access. The live checks below are
separate, opt-in commands that use provider credits.

## Python and local API

On a fresh checkout, run `make setup` once. Then run the default checks.

```bash
make check
```

This runs Ruff lint and format checks, strict mypy and pytest. Coverage includes
[import boundaries](../tests/test_import_layers.py), [enhancer contracts](../tests/test_enhancer_contract.py)
and [HTTP integration](../tests/test_http_e2e.py). The HTTP tests start the server
on loopback and exercise saved results, audio, downloads and all three demo routes
using a temporary call database. Use `make test` for pytest alone.

### Optional local models

```bash
make data
make test-e2e
```

`make data` downloads and prepares the [datasets](../DATA_LICENSES.md). Skip it if
they are already prepared. `make test-e2e` reruns pytest with `VIBENCH_E2E=1`,
including DeepFilterNet and a [picker run](../tests/test_picker_e2e.py) with
Whisper, Silero and RNNoise. Check the pytest skip count. The picker test skips
when its prepared mixes are missing.

## Web workspace

```bash
(
  cd web
  npm ci
  npm test
  npx playwright install chromium
  npm run test:browser
  npm run build:static
  npm run build
)
```

[Playwright](../web/playwright.config.ts) starts Vite on `127.0.0.1:5186`. Keep
that port free. The [Chromium tests](../web/e2e/workspace.spec.ts) intercept API
requests and use bundled audio. They cover navigation, uploads and retry, route
refresh, demo cleanup, playback, downloads, overflow and automated axe checks at
1366 × 820 and 360 × 800. Manual checks still matter for screen readers, keyboard
focus and audio quality.

Both [builds](../web/package.json) type-check the app and write to `web/dist`.
Run the regular build last so the local workspace can discover the Python API.

## Documentation

Run the documentation checks from the repository root with `uv` and GNU Make.
The first build downloads [the pinned documentation tools](../tools/docs.py)
into an isolated environment. No API keys, model weights or audio datasets are needed.

```bash
make docs
make docs-serve
```

The strict build writes the site to `.cache/docs/`. The second command serves
[the preview](http://127.0.0.1:8010) on loopback. Use `make docs-serve DOCS_PORT=8011`
if needed. After editing, rerun `make docs` in another terminal and refresh the page. Press **Ctrl+C** to stop the server.

The [documentation checks](../tools/docs.py) validate the README, guides and data
licenses. They check local links, section anchors, heading levels, image descriptions
and language tags, then parse shell, JSON and Python examples without executing them.
The build also checks [site navigation](../tools/zensical.toml). External URLs require
separate verification.

When editing a guide, link to the relevant task or section using a relative path.
Keep one page title, use consecutive heading levels and explain any charges before
the command that can incur them. In the preview, check navigation, search, media,
tables and code blocks on a phone and a desktop.

## Offline voice worker

Install the separate Pipecat environment once, then run all four test modules.

```bash
make live-agent-setup
PYTHONPATH=src .cache/live-agent/bin/python -m unittest \
  examples.live_agent.test_browser examples.live_agent.test_phone \
  examples.live_agent.test_krisp_cloud examples.live_agent.test_web_check
```

These tests use simulated services to verify [browser hang-up](../examples/live_agent/test_browser.py),
[phone consent and signatures](../examples/live_agent/test_phone.py),
[Krisp frame routing](../examples/live_agent/test_krisp_cloud.py) and
[WebRTC check behavior](../examples/live_agent/test_web_check.py).

## Opt-in live checks

**These commands can incur charges.** Configure [OpenAI and Krisp](live-agent.md#configure-live-providers)
first. `VIBENCH_KRISP_OFFLINE=1` controls benchmark and picker replay only. Live
workers still contact their providers.

Use a 1–15 second synthetic mono PCM16 WAV at 8 kHz. Include a follow-up request,
owner and date. Trim trailing silence.

### WebRTC

Run `make app` and `make live-agent MODE=isolated` in separate terminals.
From a third terminal, run the [WebRTC check](live-agent.md#check-webrtc-with-synthetic-speech).

```bash
PYTHONPATH=src .cache/live-agent/bin/python -m examples.live_agent.check_web_live \
  --origin http://127.0.0.1:7861 --mode isolated /path/to/synthetic-call.wav
```

Match `--mode` to the worker. `raw` uses OpenAI alone. `isolated` and `split` also
use Krisp. The check verifies greeting and reply audio, transcript order and
downloaded actions. It saves a call in the workspace database. For a separate
history, set the same `VIBENCH_CALLS_DB` path for the app and worker before startup.

### Simulated phone call

```bash
PYTHONPATH=src VIBENCH_KRISP_BACKEND=cloud .cache/live-agent/bin/python \
  -m examples.live_agent.check_phone_live /path/to/synthetic-call.wav
```

The [carrier simulation](phone-agent.md#simulate-a-carrier-with-live-providers)
uses live OpenAI and Krisp Cloud, signed local Twilio fixtures and a temporary
database. It needs no phone number or public server. Test external routing and
handset playback with the [inbound call workflow](phone-agent.md#connect-a-twilio-number).

## Local results on 14 December 2026

All 340 Python tests including model checks, 54 web unit tests, 10 Chromium tests
and 10 offline worker tests passed. Both builds, Ruff, mypy and TypeScript passed.
Two Python dependency deprecation warnings remained.

Six WebRTC sessions including reruns produced notes. Chromium used a synthetic
microphone across all three routes. The signed carrier simulation also passed.
These checks used live OpenAI and Krisp Cloud. Account charges were unverified.

The benchmark sample covered one public utterance at seven controlled noise or
competing-speech levels, three generated speech fixtures and six non-speech clips.
The [historical report](../outputs/report.md) covers a broader corpus. This run
excluded physical microphones, real Twilio calls, local VIVA and production load.
