# Live voice agent

**Live test** lets you speak to the voice agent over WebRTC. The call uses the same
audio isolation, OpenAI speech, and post-call notes as the phone workflow. After the
call, **Calls** shows the finalized transcript, summary, notes, and action items and
offers a Markdown download. The browser connection is local and needs no phone number.
[Pipecat Small WebRTC](https://docs.pipecat.ai/api-reference/client/js/transports/small-webrtc)

```text
Browser microphone → WebRTC → Pipecat
                                ├─ Voice detection and turn boundaries
                                └─ OpenAI STT → OpenAI LLM → OpenAI TTS
                                                        → WebRTC → browser speaker
```

## Try it first with the $0 demo call

**Live test** always offers a **Demo call**, even when no voice worker is running and no
key is set. It needs no microphone and makes no provider calls.

1. Run `make app` and open **Live test**.
2. Pick a route: **Raw audio**, **Krisp isolation** or **Krisp split path**. The table
   under the routes compares the same call on all three.
3. Select **Play demo call**. A scripted intake call with a TV in the room plays turn by
   turn. Words that leaked in from the TV are highlighted, and each turn shows its false
   barge-ins and clipped words. The counters above the transcript update as turns arrive.
4. When the call ends, the app opens it in **Calls** with its summary, notes, action
   items, transcript and **Download notes**.

The turns go through the same local call store and post-call path as a real call
(`src/vibench/calls/demo.py`). Only two things differ: the turn text is a fixed script,
and the notes come from a small rule-based extractor instead of OpenAI. The per-route
events illustrate what the offline benchmark measures; they are not measurements. The
turn-start delays reuse the placement test results.

| Route | What the script shows |
| --- | --- |
| Raw audio | TV speech reaches the transcript and the notes, and interrupts the assistant twice |
| Krisp isolation | No TV words and no false barge-ins, but two short answers lose their first word |
| Krisp split path | No false barge-ins and no clipped words; a little overlapping TV speech still reaches the transcript |

## Test the whole workflow from a browser

1. Run `make live-agent-setup` from the repository root. Pipecat runs in
   `.cache/live-agent`, separately from the benchmark's Python environment.
2. Set `OPENAI_API_KEY` and `KRISP_API_KEY` in the local `.env` or shell.
   See `.env.example` for model and voice overrides.
3. Run `make app` and `make live-agent MODE=isolated` in separate terminals.
   Open **Live test** in the picker and start a call. Allow microphone access when
   your browser asks.
4. Try a request with an explicit follow-up, owner, and date, then wait for the
   assistant to respond. End the call and review the notes in **Calls**.
   Use **Download notes** to save a Markdown copy.

Krisp Cloud processes the caller audio, and OpenAI transcribes the isolated speech,
generates replies, and produces the notes. Sessions save finalized conversation turns
and derived notes in the same local SQLite database as the phone runner.
Both processes need the same `VIBENCH_CALLS_DB` value if you override it.
For an inbound phone number, call history, and notes, see [Phone agent](phone-agent.md).

## Add Krisp isolation

Set `KRISP_API_KEY` to use Krisp Cloud Voice Isolation with
`make live-agent MODE=isolated` or `MODE=split`. The Cloud worker sends audio to
Krisp over a realtime WebSocket and uses Pipecat Smart Turn.
[Krisp Cloud Voice Isolation](https://developers-docs.krisp.ai/docs/realtime-voice-isolation)

### Local Krisp VIVA

Get the VIVA Python wheel and model files from the Krisp Developer Portal. Install the
wheel into the live environment and add `KRISP_VIVA_API_KEY` and the local
`KRISP_VIVA_FILTER_MODEL_PATH` to `.env`. Set `KRISP_VIVA_TURN_MODEL_PATH` to enable
Krisp Turn-Taking. Otherwise Pipecat Smart Turn handles end-of-turn detection.
The runner selects local VIVA when its key and filter model are set, and uses Cloud
when only the Cloud key is set. Set `VIBENCH_KRISP_BACKEND=cloud` or `viva` to pick
a specific backend.
[Krisp VIVA for Pipecat](https://developers-docs.krisp.ai/docs/pipecat)

```bash
uv pip install --python .cache/live-agent/bin/python /path/to/krisp_audio.whl
make live-agent MODE=isolated
make live-agent MODE=split
```

Run each mode in its own terminal if you want to switch between them from the launcher.

| Mode | Voice detection input | Transcription input | Client |
| --- | --- | --- | --- |
| Raw | Raw microphone audio | Raw microphone audio | [Port 7862](http://127.0.0.1:7862/client/) |
| Isolated | Krisp output | Krisp output | [Port 7864](http://127.0.0.1:7864/client/) |
| Split | Krisp output | Raw microphone audio | [Port 7865](http://127.0.0.1:7865/client/) |

Keep the microphone, scenario, voice, and speech providers fixed when comparing routes.
Try a short answer, a pause mid-thought, nearby background speech, and a deliberate
interruption. The offline picker can quantify accuracy and false triggers on recordings.
Use the live call to check audible response time and interruption behavior before deploying.

## Verify the web path with synthetic speech

With the picker and isolated worker running, the check below negotiates WebRTC through
the same picker endpoints, sends audio, listens for the agent, ends the session, and
checks the Markdown download. It uses provider credits. Use an 8 kHz mono PCM16 WAV of a
synthetic request with a follow-up. The check saves a record in the database the workers
are using.

```bash
PYTHONPATH=src .cache/live-agent/bin/python -m examples.live_agent.check_web_live \
  --origin http://127.0.0.1:7861 /path/to/synthetic-call.wav
```
