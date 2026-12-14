# Inbound phone agent

[Documentation](index.md) · [Quick start](index.md#quick-start) · [Browser voice agent](live-agent.md)

- [Free phone test](#run-the-free-phone-test) checks signed requests, consent and saved notes locally.
- [Carrier simulation](#simulate-a-carrier-with-live-providers) uses live OpenAI and Krisp with synthetic audio and a temporary database.
- [Inbound call](#connect-a-twilio-number) also uses Twilio, a public endpoint and the workspace database.

**Both live paths can incur charges.** `VIBENCH_KRISP_OFFLINE=1` affects file
benchmarks and picks only. The [phone worker](../examples/live_agent/phone.py)
converts Twilio’s 8 kHz mono μ-law stream to 16 kHz PCM. Krisp Cloud receives the
caller audio when selected. VIVA runs isolation locally. OpenAI receives isolated
audio for transcription and text for replies, speech synthesis and notes.

Run `make setup` once on a fresh checkout. All three workflows use the same worker
environment. Install it from the repository root.

```bash
make live-agent-setup
```

## Run the free phone test

This test needs no keys, phone number or public endpoint.

```bash
PYTHONPATH=src .cache/live-agent/bin/python \
  -m unittest examples.live_agent.test_phone
```

Expect `OK`. The [test](../examples/live_agent/test_phone.py) checks the disclosure,
digit selection, rejection of unsigned requests, signed WebSocket setup and
persistence of a simulated transcript and notes in a temporary database.

## Simulate a carrier with live providers

This paid check runs the phone app in process. It needs no Twilio account, public
URL or running workspace.

1. Set `OPENAI_API_KEY` and `KRISP_API_KEY` in the repository’s ignored `.env` for
   Krisp Cloud. Nonempty shell values take precedence.
2. Prepare a 1–15 second mono PCM16 WAV at 8 kHz with a synthetic follow-up request.
   Try “Please have Alex send the revised quote by June 12, 2027.”
3. Run the command below with the path to your clip. For [local VIVA](live-agent.md#krisp-backends),
   configure the SDK and replace `cloud` with `viva`.

```bash
PYTHONPATH=src VIBENCH_KRISP_BACKEND=cloud \
  .cache/live-agent/bin/python \
  -m examples.live_agent.check_phone_live \
  /path/to/synthetic-call.wav
```

The [simulation](../examples/live_agent/check_phone_live.py) signs requests, sends
digit **1** and streams μ-law packets. Expect `PASS` after outgoing media, a saved
caller turn and reply, structured action items and Markdown rendering. The temporary
database is removed on exit. Use a real call to verify public routing and playback.

## Connect a Twilio number

### 1. Configure forwarding and credentials

Forward HTTPS requests and WebSocket upgrades from your public origin on port 443
to `127.0.0.1:7866`. Expose only the phone worker. Keep the workspace and browser
workers on loopback. Preserve request paths and Twilio signature headers.

Use [.env.example](../.env.example) to configure the local `.env`. Keep credentials private.

- Set `OPENAI_API_KEY` for speech, replies and notes.
- Set `KRISP_API_KEY` and `VIBENCH_KRISP_BACKEND=cloud`, or configure
  [local VIVA](live-agent.md#krisp-backends).
- Set `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` for the account that owns the number.
- Set `PHONE_PUBLIC_URL` to the HTTPS origin only. Omit paths, credentials, queries
  and fragments. Replace the example host below with your public host.

```text
PHONE_PUBLIC_URL=https://phone.example.org
```

By default, both processes use `outputs/calls/calls.sqlite3`. For a separate call
history, set the same `VIBENCH_CALLS_DB` path for both before launch.

### 2. Start the worker and workspace

**Terminal 1** starts the phone worker. Leave it running.

```bash
make phone
```

Expect the worker to listen on `127.0.0.1:7866`. The phone route always uses
isolation. Browser worker port overrides and `MODE` apply to `make live-agent`.

In **terminal 2**, start the workspace or reuse one with the same database settings.

```bash
VIBENCH_KRISP_OFFLINE=1 make app
```

Open [Calls](http://127.0.0.1:7861/?screen=calls) on the machine running the app.

### 3. Set the webhook and place a call

1. Set the number’s inbound voice webhook to **HTTP POST** at your public origin
   followed by `/voice`. For the example above, use `https://phone.example.org/voice`.
2. Call the number. Listen to the AI and transcription disclosure, then press **1**
   to continue. Another digit or an eight-second input timeout ends the call.
3. Wait for the greeting. Ask for a follow-up with an owner and a date, wait for
   the assistant to finish and hang up.
4. Open the record in **Calls**. Review the transcript and action items.
   Select **Download notes** once the summary appears.

SQLite stores the call SID, timestamps, status, finalized turns and notes. The worker
writes no call audio files. Keep the database and downloads private. Action items
require human follow-up.

## Troubleshooting

- **Startup fails.** Check the HTTPS origin, account SID, token and provider
  settings. Restart affected processes after editing `.env`.
- **The webhook returns 403.** Match the account and public origin to the incoming
  number. Both `POST /voice` and `POST /voice/accept` require signed forms.
- **The call drops after 1.** Check WebSocket forwarding to `/media/{CallSid}/`,
  including the trailing slash and no query. The worker expects the `connected`
  and `start` events within five seconds.
- **The call ends early.** Check the worker log for media or provider errors.
  The phone conversation has a 30-minute limit.
- **Missing call.** Compare database paths. Simulated calls use a temporary
  database. See [verification](verification.md) for the scope of each test.
- **Only the transcript appears.** Notes need a finalized caller turn. Check
  `OPENAI_NOTES_MODEL`, which defaults to `OPENAI_MODEL`. Saved turns remain
  available if extraction fails.
