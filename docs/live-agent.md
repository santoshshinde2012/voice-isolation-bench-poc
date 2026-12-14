# Browser voice agent

[Documentation](index.md) · [Quick start](index.md#quick-start) · [Inbound phone calls](phone-agent.md)

Compare how each route handles the same request in **Live test**. Run commands from the repository root.

- **Free demo** replays scripted text locally. It needs no keys, microphone or voice worker.
- **Microphone calls and synthetic checks** use paid OpenAI services. Isolated and split
  routes also use Krisp. `VIBENCH_KRISP_OFFLINE=1` affects file benchmarks and picks only.

## Try the free demo

Run `make setup` once on a fresh checkout. In **terminal 1**, start the workspace.

```bash
VIBENCH_KRISP_OFFLINE=1 make app
```

1. Open [Live test](http://127.0.0.1:7861/?screen=live-test). The voice agent can be offline.
2. Under **Demo call**, choose **Raw audio** and select **Play demo call**.
3. Watch the highlighted TV speech and interruption counters. At the end, **Calls**
   opens the saved transcript and rule-based notes. **End demo call** keeps the turns saved so far.
4. Repeat with **Krisp split path** to compare the same conversation.

The [script](../src/vibench/calls/demo.py) illustrates recognition errors and reuses
turn-start delays from the placement benchmark. Measure your own recordings with
the [offline picker](picker.md).

## Configure live providers

In **terminal 2**, install the Pipecat environment once.

```bash
make live-agent-setup
```

Set `OPENAI_API_KEY` in the git-ignored `.env`. Nonempty shell values take precedence.
See [.env.example](../.env.example) for voice and model settings. Notes use
`OPENAI_MODEL` unless you set `OPENAI_NOTES_MODEL`.

OpenAI receives audio for transcription and text for replies, speech synthesis and
notes. The [call store](../src/vibench/calls/repository.py) saves finalized turns,
notes and metadata in `outputs/calls/calls.sqlite3`. It writes no call
audio files. Keep the database and downloaded notes private. To separate test calls,
set the same `VIBENCH_CALLS_DB` path for the app and worker before startup.

### Krisp backends

For `raw`, continue to [Make a microphone call](#make-a-microphone-call).
For `isolated`, `split` or phone calls, choose one [isolation backend](../examples/live_agent/bot.py).

**Krisp Cloud** streams caller audio to Krisp over a WebSocket. Set `KRISP_API_KEY`
and `VIBENCH_KRISP_BACKEND=cloud`.

**Local VIVA** runs isolation on your machine. OpenAI still processes speech.
Install the SDK wheel using its actual file path.

```bash
uv pip install --python .cache/live-agent/bin/python \
  /path/to/krisp_audio.whl
```

Set `VIBENCH_KRISP_BACKEND=viva`, `KRISP_VIVA_API_KEY` and `KRISP_VIVA_FILTER_MODEL_PATH`
with an existing `.kef` filter model. For Krisp turn detection, also set
`KRISP_VIVA_TURN_MODEL_PATH` to a compatible `.kef` model. Otherwise the worker uses Pipecat Smart Turn.

The default `auto` setting selects VIVA with both key and filter path, Cloud with
neither, and fails at startup if only one is set.

## Make a microphone call

**Terminal 1** runs `make app`. Reuse the demo workspace unless you changed shared
database or port settings.

In **terminal 2**, start the raw worker with your OpenAI key configured.

```bash
make live-agent MODE=raw
```

For other routes, replace `raw` with `isolated` or `split`. Use one terminal per worker.

| Mode | Voice detection | Transcription |
| --- | --- | --- |
| `raw` | Original | Original |
| `isolated` | Isolated | Isolated |
| `split` | Isolated | Original |

1. Open **Live test**. Select **Check again** if offline or **Refresh routes** after
   starting another worker. Check the selected route under **Audio routing**.
2. Select **Start call**, allow microphone access and wait for the greeting.
3. Ask for a follow-up with an owner and a date. Try “Please have Alex send the revised
   quote by June 12, 2027.”
4. Wait for the reply, then select **End call**. **Calls** opens the transcript.
   When the notes are ready, review the action items and select **Download notes** for Markdown.

To compare routes, repeat the same request with the same microphone, room and voice settings.

### Change a busy port

Set the worker override in `.env`.

- Raw uses 7862 by default. Set `VIBENCH_AGENT_RAW_PORT`.
- Isolated uses 7864. Set `VIBENCH_AGENT_ISOLATED_PORT`.
- Split uses 7865. For example, set `VIBENCH_AGENT_SPLIT_PORT=7867`.

Use distinct, available ports. Restart both the app and affected workers.
`make app PORT=7870` changes the workspace port independently.

## Check WebRTC with synthetic speech

**This check uses provider credits and saves a call.** Keep the app and one worker
running. Prepare a 1–15 second mono PCM16 WAV at 8 kHz with a specific follow-up,
owner and date. Trim trailing silence.

In **terminal 3**, use the workspace origin and match `--mode` to the worker.
This example uses `raw`. Omitting `--mode` selects `isolated`.

```bash
PYTHONPATH=src .cache/live-agent/bin/python \
  -m examples.live_agent.check_web_live \
  --origin http://127.0.0.1:7861 --mode raw \
  /path/to/synthetic-call.wav
```

Expect `PASS` after the [check](../examples/live_agent/check_web_live.py) verifies
greeting and reply audio, transcript order, and the call ID and tasks in Markdown.
Each audio phase needs three consecutive frames at about −46 dBFS or higher. Test
the microphone and speakers in the browser. See [verification](verification.md) for offline tests.

## Troubleshooting

- **Live test is missing.** Open the local app. The static preview only shows saved benchmarks.
- **A route is missing.** Check the worker terminal and [available routes](http://127.0.0.1:7861/api/live-agent).
  Confirm both processes use the same ports. Refresh routes between calls.
- **No sound.** Check microphone permission and the output device. Select **Play assistant audio**
  if the browser blocks playback.
- **A call is missing.** Compare the app and worker database paths, including any shell overrides.
- **Notes are missing.** The worker needs a finalized caller turn. Check the worker log and
  notes model. If extraction fails, the saved transcript remains available.
