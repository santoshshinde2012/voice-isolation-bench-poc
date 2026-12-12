"""Signed phone workflow regression test. Run in the optional agent environment."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from xml.etree import ElementTree

from examples.live_agent.phone import CallStream, PhoneConfig, TranscriptSink, create_phone_app
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from vibench.calls.models import CallSummary, Utterance
from vibench.calls.repository import SQLiteCallStore


class PhoneTest(TestCase):
    def test_consent_signed_media_and_post_call_notes(self) -> None:
        call_sid = "CA" + "1" * 32
        stream_sid = "MZ" + "2" * 32
        account_sid = "AC" + "3" * 32
        config = PhoneConfig("https://phone.example.test", account_sid, "test-token")
        signer = RequestValidator(config.auth_token)

        async def run_call(
            websocket: WebSocket, stream: CallStream, on_transcript: TranscriptSink
        ) -> None:
            self.assertEqual(stream, CallStream(call_sid, stream_sid))
            await on_transcript("assistant", "How can I help?")
            await on_transcript("user", "Please send a written quote.")
            self.assertEqual((await websocket.receive_json())["event"], "stop")

        async def summarize(transcript: Sequence[Utterance]) -> CallSummary:
            self.assertEqual([turn.speaker for turn in transcript], ["assistant", "caller"])
            return CallSummary(overview="The caller requested a quote.", notes=[], actions=[])

        with TemporaryDirectory() as directory:
            store = SQLiteCallStore(Path(directory) / "calls.db")
            store.initialize()
            with TestClient(create_phone_app(config, store, run_call, summarize)) as client:

                def signed_post(path: str, data: dict[str, str]) -> str:
                    signature = signer.compute_signature(config.public_url + path, data)
                    response = client.post(
                        path, data=data, headers={"X-Twilio-Signature": signature}
                    )
                    self.assertEqual(response.status_code, 200)
                    return response.text

                form = {"AccountSid": account_sid, "CallSid": call_sid}
                self.assertEqual(client.post("/voice", data=form).status_code, 403)
                self.assertIsNotNone(
                    ElementTree.fromstring(signed_post("/voice", form)).find("Gather")
                )
                denied = signed_post("/voice/accept", form | {"Digits": "2"})
                self.assertIsNone(ElementTree.fromstring(denied).find("Connect"))
                allowed = signed_post("/voice/accept", form | {"Digits": "1"})
                stream = ElementTree.fromstring(allowed).find("Connect/Stream")
                assert stream is not None
                path = f"/media/{call_sid}/"
                self.assertEqual(stream.attrib["url"], config.stream_url + path)
                with self.assertRaises(WebSocketDisconnect), client.websocket_connect(path):
                    self.fail("The connection must be signed.")
                signature = signer.compute_signature(config.stream_url + path, {})
                with client.websocket_connect(
                    path, headers={"X-Twilio-Signature": signature}
                ) as ws:
                    ws.send_json({"event": "connected"})
                    ws.send_json(
                        {
                            "event": "start",
                            "start": {
                                "accountSid": account_sid,
                                "streamSid": stream_sid,
                                "callSid": call_sid,
                                "mediaFormat": {
                                    "encoding": "audio/x-mulaw",
                                    "sampleRate": 8000,
                                    "channels": 1,
                                },
                            },
                        }
                    )
                    ws.send_json({"event": "stop"})
                    with self.assertRaises(WebSocketDisconnect):
                        ws.receive_json()
            call = store.get(call_sid)
            assert call is not None and call.summary is not None
            self.assertEqual(call.status, "complete")
            self.assertEqual(call.summary.overview, "The caller requested a quote.")


if __name__ == "__main__":
    main()
