# Configuration, costs and privacy

[Documentation](index.md) · [Browser calls](live-agent.md) · [Phone calls](phone-agent.md)

Start with the saved benchmark or scripted call to explore the workspace without
provider fees. Before uploading a recording, check which services can receive it
and where a copy will remain.

## Choose a processing mode

| Workflow | Where processing happens |
|---|---|
| Saved example and scripted call | Bundled results and a local script. No provider keys required. |
| Local file comparison | Local models. First use can download weights. |
| Krisp Cloud file comparison | Uncached inputs can be streamed to Krisp and billed, including extra audio from optional checks. |
| Raw browser call | OpenAI handles transcription, replies, speech and notes. |
| Isolated or split browser call | OpenAI plus Krisp Cloud or licensed local VIVA isolation. |
| Inbound phone call | Twilio carries the call. OpenAI and the selected Krisp backend process it. |

**Replay has a limited scope.** `VIBENCH_KRISP_OFFLINE=1` restricts the Krisp API option
in file benchmarks and the picker to cached outputs. It does not disable live providers,
dataset and model downloads, font downloads or the optional network probe.
The [deployment checks](picker.md#deployment-readiness) run after audio processing.
Selecting `zero_egress` cannot prevent an upload.

## Configure the local workspace

Run `make setup` from a fresh checkout. It copies [the configuration template](../.env.example)
to `.env` if that file is missing. Keep credentials in the ignored `.env` or the process
environment. Nonempty shell variables win. Restart the workspace and affected workers
after changing settings.

- **File comparisons** use [configs/default.yaml](../configs/default.yaml).
  The CLI reads the configured options. In the web picker, leave **Include Krisp** off
  to omit that option.
- **Live calls** use a separate worker environment. See the
  [browser provider settings](live-agent.md#configure-live-providers) for OpenAI models,
  Krisp Cloud and VIVA. Local VIVA applies to live isolation only. OpenAI still receives
  audio for transcription.
- **Inbound calls** require the [Twilio webhook and consent setup](phone-agent.md#connect-a-twilio-number).
  Keep the workspace and browser workers on loopback.

## Run a paid file comparison

**The following commands can spend provider credits.** Use recordings you have
permission to send. Set `KRISP_API_KEY` and leave `VIBENCH_KRISP_OFFLINE` unset in
both the shell and `.env`. Confirm which [options and caches](benchmark-reference.md#krisp-access-and-replay)
are active. Use a small input directory for the first run.

```bash
make pick INPUT=./my_calls BUDGET=100 SCENARIO=phone
```

For the full study, prepare the [datasets](../DATA_LICENSES.md) with `make data`
and run `make bench` with the same settings. To use the web picker, launch
`make app`, choose **New benchmark** and enable **Include Krisp**.

The [cost inputs](../configs/default.yaml) are estimates. Compare them with your
own provider terms and usage records. A saved demo or report does not populate
the API cache. See [historical timing and cost](results.md#historical-api-timing-and-cost).

## Local data and retention

| Default location | What to protect |
|---|---|
| `data/cache/` | Enhanced audio and timing metadata for the benchmark and picker |
| `outputs/picker/runs/` | Original and processed playback files, input names, transcripts, reports and exports |
| `outputs/results/` | Per-recording benchmark rows, which can include transcript text |
| `outputs/calls/calls.sqlite3` | Call metadata, finalized turns, summaries and action items |

The call worker writes no audio recordings. Provider processing still applies.
Use the same `VIBENCH_CALLS_DB` path for the workspace and its workers to share call
history. Use another path for test calls if you want to keep them separate.

**Check the output path before regenerating results.** `make report` replaces the
tracked report, summaries and charts by default. The [benchmark guide](benchmark-reference.md#run-the-benchmark)
explains how to direct a run elsewhere. `make clean` deletes picker history and tool
caches. It leaves other data, including the default call database, in place.
