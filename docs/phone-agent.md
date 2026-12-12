# Inbound phone agent

Call a configured Twilio number. After the disclosure, press **1** to talk to the
assistant. When the call ends, open **Calls** in the local picker to review the
transcript, summary, notes, and action items or download the notes as Markdown.

```text
Telephone → Twilio → Pipecat → Krisp Voice Isolation → OpenAI transcription
OpenAI transcription → OpenAI chat → OpenAI speech → Pipecat → Twilio → Telephone

Finalized turns → local SQLite → OpenAI structured call notes → Calls workspace
```

The worker uses Pipecat to decode Twilio's 8 kHz μ-law and pass 16 kHz PCM to
Krisp Voice Isolation. OpenAI transcribes the isolated audio, generates and
speaks the reply, and extracts the post-call notes. Voice activity and turn timing
use the isolated audio.
[Krisp Cloud Voice Isolation](https://developers-docs.krisp.ai/docs/realtime-voice-isolation) ·
[Twilio Media Streams](https://www.twilio.com/docs/voice/media-streams) ·
[OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

## Set up a pilot call

1. Run `make setup` if the benchmark environment is missing, then run
   `make live-agent-setup` from the repository root.
2. Set `OPENAI_API_KEY`, `KRISP_API_KEY`, `TWILIO_ACCOUNT_SID`, and
   `TWILIO_AUTH_TOKEN` in the local `.env`. The first two enable the AI pipeline.
   The Twilio credentials validate requests from the number receiving calls.
3. Provide a public HTTPS origin on port 443 that forwards HTTPS and WebSocket
   upgrades to `127.0.0.1:7866`. Set `PHONE_PUBLIC_URL` to that origin and run
   `make phone`. Configure the voice-capable Twilio number's inbound webhook to
   **POST** to `https://your-phone-origin/voice`. The webhook and media stream
   validate Twilio signatures against this configured origin. Route the public
   origin to the phone worker's port only.
   [Twilio signature validation](https://www.twilio.com/docs/usage/security#validating-requests)
4. Run `make app`, call the number, and press **1**. Ask for a concrete follow-up
   and give an explicit owner and calendar date. Pause briefly before hanging up
   so the last turn can finish transcribing. Open **Calls** and review the
   notes and Markdown download once they appear.

For a local development session with an existing ngrok account, run `ngrok http 7866`
to obtain the HTTPS origin. In the Twilio number's **Voice configuration** set
**A call comes in** to **Webhook**, with **HTTP POST** and the origin followed by
`/voice`. Use the Account SID and Auth Token for the account that owns the number.
[Twilio inbound setup](https://www.twilio.com/docs/voice/tutorials/how-to-respond-to-incoming-phone-calls)

To try the same conversation and notes in the browser before connecting the number,
see [Live voice agent](live-agent.md).

The default Cloud path sends caller audio to Krisp and uses Pipecat Smart Turn.
For local isolation, install the VIVA SDK and configure its key and model as
described in [Live voice agent](live-agent.md). Select a specific backend with
`VIBENCH_KRISP_BACKEND=cloud` or `VIBENCH_KRISP_BACKEND=viva`.

The default speech models and voice are in `.env.example`. The notes extractor uses
the default chat model unless `OPENAI_NOTES_MODEL` is set. Notes generation can fail
while the transcript remains available. Action items are a reviewable record of
follow-ups from the call.

The pilot stores the call IDs, finalized transcript turns, and derived notes in
`outputs/calls/calls.sqlite3` by default. The public phone worker serves Twilio
signaling and media; the local picker serves call history. Both processes need
the same `VIBENCH_CALLS_DB` path if you override it. The worker does not save
audio recordings. Real calls can use Twilio and OpenAI credits.

## Offline verification

```bash
PYTHONPATH=src .cache/live-agent/bin/python -m unittest examples.live_agent.test_phone
```

The test signs sample Twilio requests, exercises the consent and WebSocket
flow, and verifies persisted notes using a local stand-in for the speech pipeline.

## Test the configured providers

Run a simulated carrier call against the real Krisp and OpenAI providers. Use an
8 kHz mono PCM16 WAV containing a short synthetic request for a follow-up.
The check uses provider credits and an isolated temporary database.

```bash
PYTHONPATH=src VIBENCH_KRISP_BACKEND=cloud .cache/live-agent/bin/python \
  -m examples.live_agent.check_phone_live /path/to/synthetic-call.wav
```

The check exercises signed call setup, audio in and out, transcript persistence,
structured action items, and the Markdown export. A call from a physical phone
uses the Twilio number and public webhook from the setup above.
