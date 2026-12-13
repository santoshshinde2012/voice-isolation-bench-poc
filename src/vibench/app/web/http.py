"""Starlette application: JSON API plus the built static frontend.

Routes validate and delegate. They do not score audio or call a paid isolation API.
"""

from __future__ import annotations

import logging
import os
import tempfile
from asyncio import Lock
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast
from unicodedata import normalize
from urllib.parse import quote
from uuid import UUID

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ExceptionHandler

from vibench.app.web.catalog import catalog_from_config
from vibench.app.web.errors import RunNotFoundError
from vibench.app.web.models import APIModel, Catalog, KrispSelection, PickCommand
from vibench.app.web.paths import demo_dir, dist_dir
from vibench.app.web.picker_adapter import PickerPort, ServicePicker
from vibench.app.web.repository import CompositeRunStore, RunStore, SavedRunStore, StaticDemoStore
from vibench.calls.demo import (
    DEMO_ROUTES,
    ROUTE_LABELS,
    SCRIPTS,
    DemoCallError,
    DemoCallService,
    route_metrics,
)
from vibench.calls.models import CallDetail
from vibench.calls.notes import render_notes
from vibench.calls.repository import CallReader, SQLiteCallStore, call_database_path
from vibench.datasets.user_folder import AUDIO_SUFFIXES, InputError
from vibench.live_agent import (
    AGENT_PORTS,
    SIGNAL_LIMIT,
    AgentUnavailableError,
    SignalAgent,
    SignalOperation,
    discover_agent_modes,
    signal_agent,
)
from vibench.picker.service import PickerService

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 40 * 1024 * 1024
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def _dump(model: APIModel) -> JSONResponse:
    return JSONResponse(model.model_dump(by_alias=True, mode="json"))


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def _form_bool(value: object) -> bool:
    return str(value or "").lower() in {"1", "true", "yes", "on"}


def _is_local(request: Request) -> bool:
    return (
        request.url.hostname in _LOOPBACK
        and request.client is not None
        and request.client.host in _LOOPBACK
    )


def _reject_cross_site(request: Request, message: str) -> None:
    """Refuse a browser request that another site started.

    A form post is a simple CORS request, so any open tab could otherwise start a
    benchmark (and spend live Krisp time) on this local server. Requests without an
    Origin header, such as curl or the CLI, are not browser cross-site requests.
    """
    origin = request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{request.url.netloc}":
        raise HTTPException(403, message)


def _session_id(value: str) -> str:
    try:
        if str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise HTTPException(404, "Call session not found.")


def create_app(
    *,
    store: RunStore,
    picker: PickerPort,
    catalog: Catalog,
    dist: Path | None,
    live_agents: Callable[[], dict[str, str]] = discover_agent_modes,
    calls: CallReader | None = None,
    live_signal: SignalAgent = signal_agent,
    demo_calls: DemoCallService | None = None,
) -> Starlette:
    """Build the ASGI app. Pass fakes in tests; :func:`create_service_app` wires the real ones."""

    # Serialize preset preparation and model runs while the server continues serving reads.
    picker_lock = Lock()

    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "mode": "live"})

    async def live_agent_status(request: Request) -> JSONResponse:
        if request.url.hostname not in _LOOPBACK:
            return JSONResponse({"available": False, "message": "Live test is a local workflow."})
        modes = await run_in_threadpool(live_agents)
        return JSONResponse(
            {"available": bool(modes), "modeUrls": modes},
            headers={"Cache-Control": "no-store"},
        )

    async def relay_live_signal(request: Request, operation: SignalOperation) -> Response:
        mode = str(request.path_params["mode"])
        if not _is_local(request) or mode not in AGENT_PORTS:
            raise HTTPException(404, "Live test is available in the local workspace.")
        _reject_cross_site(request, "Open Live test from the local workspace.")
        session = ""
        if operation != "start":
            session = _session_id(str(request.path_params["session_id"]))
        body = bytearray()
        if operation in {"offer", "ice"}:
            if request.headers.get("content-type", "").split(";", 1)[0] != "application/json":
                raise HTTPException(415, "WebRTC signaling requires JSON.")
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > SIGNAL_LIMIT:
                    raise HTTPException(413, "The WebRTC signaling request was too large.")
        try:
            status, payload = await run_in_threadpool(
                live_signal, mode, operation, session, bytes(body)
            )
        except AgentUnavailableError:
            raise HTTPException(503, "The live voice worker is unavailable.") from None
        if status >= 400:
            return _error(status, "The voice worker could not complete the call request.")
        if status == 204:
            return Response(status_code=204)
        return Response(
            payload, status, media_type="application/json", headers={"Cache-Control": "no-store"}
        )

    async def start_live_call(request: Request) -> Response:
        return await relay_live_signal(request, "start")

    async def live_call_offer(request: Request) -> Response:
        return await relay_live_signal(request, "ice" if request.method == "PATCH" else "offer")

    async def end_live_call(request: Request) -> Response:
        return await relay_live_signal(request, "end")

    def check_call_access(request: Request) -> CallReader:
        if calls is None or not _is_local(request):
            raise HTTPException(404, "Calls are available in the local workspace.")
        return calls

    async def list_calls(request: Request) -> JSONResponse:
        items = await run_in_threadpool(check_call_access(request).list)
        return JSONResponse(
            {"calls": [item.model_dump(mode="json", by_alias=True) for item in items]},
            headers={"Cache-Control": "no-store"},
        )

    async def find_call(request: Request) -> CallDetail:
        call = await run_in_threadpool(
            check_call_access(request).get, str(request.path_params["call_id"])
        )
        if call is None:
            raise HTTPException(404, "Call not found.")
        return call

    async def get_call(request: Request) -> JSONResponse:
        call = await find_call(request)
        return JSONResponse(
            call.model_dump(mode="json", by_alias=True),
            headers={"Cache-Control": "no-store"},
        )

    async def download_call_notes(request: Request) -> Response:
        call = await find_call(request)
        if call.summary is None:
            raise HTTPException(404, "Notes are unavailable for this call.")
        filename = quote(f"call-{call.id}-notes.md", safe="")
        return Response(
            render_notes(call),
            media_type="text/markdown",
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
                "X-Content-Type-Options": "nosniff",
            },
        )

    def check_demo_access(request: Request) -> DemoCallService:
        if demo_calls is None or not _is_local(request):
            raise HTTPException(404, "Demo calls are available in the local workspace.")
        _reject_cross_site(request, "Open Live test from the local workspace.")
        return demo_calls

    async def list_demo_routes(request: Request) -> JSONResponse:
        check_demo_access(request)
        routes = []
        for mode in DEMO_ROUTES:
            metrics = route_metrics(mode)
            routes.append(
                {
                    "mode": mode,
                    "label": ROUTE_LABELS[mode],
                    "metrics": {
                        "turns": metrics.turns,
                        "falseBargeIns": metrics.false_barge_ins,
                        "bystanderWords": metrics.bystander_words,
                        "clippedWords": metrics.clipped_words,
                        "turnStartDelayMs": metrics.turn_start_delay_ms,
                    },
                    "turns": [
                        {
                            "speaker": turn.speaker,
                            "text": turn.text,
                            "pauseMs": turn.pause_ms,
                            "bystanderWords": turn.bystander_words,
                            "clippedWords": turn.clipped_words,
                            "falseBargeIn": turn.false_barge_in,
                            "leaked": turn.leaked,
                        }
                        for turn in SCRIPTS[mode]
                    ],
                }
            )
        return JSONResponse({"routes": routes}, headers={"Cache-Control": "no-store"})

    async def start_demo_call(request: Request) -> JSONResponse:
        service = check_demo_access(request)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(400, "Send the demo route as JSON.") from None
        mode = payload.get("mode") if isinstance(payload, dict) else None
        if mode not in DEMO_ROUTES:
            raise HTTPException(400, "Choose raw, isolated, or split for the demo call.")
        call_id = await run_in_threadpool(service.start, mode)
        return JSONResponse({"id": call_id, "mode": mode}, status_code=201)

    async def append_demo_turn(request: Request) -> Response:
        service = check_demo_access(request)
        call_id = str(request.path_params["call_id"])
        try:
            index = int(str(request.path_params["index"]))
            await run_in_threadpool(service.append_turn, call_id, index)
        except (ValueError, DemoCallError):
            raise HTTPException(409, "This demo call turn is out of order.") from None
        return Response(status_code=204)

    async def end_demo_call(request: Request) -> JSONResponse:
        service = check_demo_access(request)
        call_id = str(request.path_params["call_id"])
        try:
            await service.end(call_id)
        except DemoCallError:
            raise HTTPException(404, "Demo call not found.") from None
        return JSONResponse({"id": call_id})

    async def get_catalog(_: Request) -> JSONResponse:
        return _dump(catalog)

    async def list_runs(_: Request) -> JSONResponse:
        rows = [item.model_dump(by_alias=True, mode="json") for item in store.list_summaries()]
        return JSONResponse(rows)

    async def get_run(request: Request) -> JSONResponse:
        document = store.get(str(request.path_params["run_id"]))
        return _dump(document)

    async def audio(request: Request) -> FileResponse:
        path = store.audio_path(
            str(request.path_params["run_id"]),
            str(request.path_params["stem"]),
            str(request.path_params["option"]),
        )
        return FileResponse(path, media_type="audio/wav")

    async def download(request: Request) -> FileResponse:
        path = store.download_path(
            str(request.path_params["run_id"]),
            str(request.path_params["name"]),
        )
        return FileResponse(path, filename=path.name)

    def krisp_selection(value: object) -> KrispSelection:
        mode = str(value or "auto")
        if mode == "live":
            if catalog.krisp.status != "ready":
                raise InputError(
                    "Live Krisp is unavailable. Check the server setup or continue without it."
                )
            return "live"
        if mode == "off":
            return "off"
        if mode in ("published", "cached"):
            required_status = "key_required" if mode == "published" else "offline"
            if catalog.krisp.status != required_status:
                raise InputError(
                    "Krisp availability changed. Reload the workspace and choose again."
                )
            return "auto"
        if mode == "auto":
            return "auto"
        raise InputError("Choose auto, live, published, cached, or off for Krisp.")

    async def preset(request: Request) -> JSONResponse:
        _reject_cross_site(request, "Start benchmarks from the local workspace.")
        mode = krisp_selection(request.query_params.get("krisp"))
        async with picker_lock:
            document = await run_in_threadpool(
                picker.run_preset, str(request.path_params["name"]), mode
            )
        return _dump(document)

    async def create_run(request: Request) -> JSONResponse:
        _reject_cross_site(request, "Start benchmarks from the local workspace.")
        with tempfile.TemporaryDirectory(
            prefix="vibench-upload-", ignore_cleanup_errors=True
        ) as staging:
            paths: list[Path] = []
            recording_stems: set[str] = set()
            async with request.form() as form:
                uploads = [item for item in form.getlist("files") if isinstance(item, UploadFile)]
                if not uploads:
                    return _error(400, "Upload at least one recording, or pick a sample.")
                if sum(upload.size or 0 for upload in uploads) > MAX_UPLOAD_BYTES:
                    return _error(400, "Upload is larger than 40 MB.")
                command = PickCommand(
                    budget_ms=_optional_float(form.get("budget_ms")),
                    scenario=str(form.get("scenario") or "any"),
                    telephony=_form_bool(form.get("telephony")),
                    monthly_hours=_optional_float(form.get("monthly_hours")),
                    compliance=[str(item) for item in form.getlist("compliance")],
                    network=str(form.get("network") or ""),
                    transcripts=str(form.get("transcripts") or ""),
                    krisp=krisp_selection(form.get("krisp")),
                )
                for upload in uploads:
                    name = Path(upload.filename or "audio.wav").name
                    if not name or name in {".", ".."}:
                        return _error(400, "Upload file names must be plain file names.")
                    dest = Path(staging) / name
                    payload = await upload.read()
                    try:
                        with dest.open("xb") as handle:
                            handle.write(payload)
                    except FileExistsError:
                        return _error(400, f"More than one uploaded file is named {name!r}.")
                    if dest.suffix.lower() in AUDIO_SUFFIXES:
                        # Saved playback and transcript comparisons use the stem as the file ID.
                        stem = normalize("NFC", dest.stem).casefold()
                        if stem in recording_stems:
                            return _error(
                                400, "Give each recording a unique name before its extension."
                            )
                        recording_stems.add(stem)
                    paths.append(dest)
                if (
                    catalog.max_recordings is not None
                    and len(recording_stems) > catalog.max_recordings
                ):
                    return _error(
                        400, f"Use at most {catalog.max_recordings} recordings per benchmark."
                    )
            async with picker_lock:
                document = await run_in_threadpool(picker.run_uploads, paths, command)
        return _dump(document)

    async def on_error(_: Request, exc: Exception) -> Response:
        if isinstance(exc, RunNotFoundError):
            return _error(404, f"No saved run named {exc.run_id!r}.")
        if isinstance(exc, InputError):
            return _error(400, str(exc))
        if isinstance(exc, HTTPException):
            detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
            return _error(exc.status_code, detail)
        log.exception("request failed")
        return _error(
            500, "The local runner hit an unexpected error. Check its logs, then try again."
        )

    routes: list[Route | Mount] = [
        Route("/api/health", health),
        Route("/api/live-agent", live_agent_status),
        Route("/api/live-agent/{mode}/start", start_live_call, methods=["POST"]),
        Route(
            "/api/live-agent/{mode}/sessions/{session_id}/api/offer",
            live_call_offer,
            methods=["POST", "PATCH"],
        ),
        Route("/api/live-agent/{mode}/sessions/{session_id}/end", end_live_call, methods=["POST"]),
        Route("/api/demo-calls", list_demo_routes),
        Route("/api/demo-calls", start_demo_call, methods=["POST"]),
        Route("/api/demo-calls/{call_id}/turns/{index}", append_demo_turn, methods=["POST"]),
        Route("/api/demo-calls/{call_id}/end", end_demo_call, methods=["POST"]),
        Route("/api/calls", list_calls),
        Route("/api/calls/{call_id}/notes.md", download_call_notes),
        Route("/api/calls/{call_id}", get_call),
        Route("/api/catalog", get_catalog),
        Route("/api/runs", list_runs),
        Route("/api/runs", create_run, methods=["POST"]),
        Route("/api/runs/{run_id}", get_run),
        Route("/api/runs/{run_id}/audio/{stem}/{option}", audio),
        Route("/api/runs/{run_id}/downloads/{name}", download),
        Route("/api/presets/{name}", preset, methods=["POST"]),
    ]
    if dist is not None and (dist / "index.html").is_file():
        routes.append(Mount("/", app=StaticFiles(directory=dist, html=True), name="ui"))
    handlers: dict[Any, ExceptionHandler] = {
        Exception: cast(ExceptionHandler, on_error),
        RunNotFoundError: cast(ExceptionHandler, on_error),
        InputError: cast(ExceptionHandler, on_error),
        HTTPException: cast(ExceptionHandler, on_error),
    }
    return Starlette(routes=routes, exception_handlers=handlers)


def _optional_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def create_service_app(
    service: PickerService,
    *,
    dist: Path | None = None,
    demo: Path | None = None,
) -> Starlette:
    """Composition root for ``vibench app``."""
    store = CompositeRunStore(
        SavedRunStore(service),
        StaticDemoStore(demo if demo is not None else demo_dir()),
    )
    call_store = SQLiteCallStore(call_database_path())
    return create_app(
        store=store,
        picker=ServicePicker(service),
        catalog=catalog_from_config(service.cfg, os.environ),
        dist=dist_dir() if dist is None else dist,
        calls=call_store,
        demo_calls=DemoCallService(call_store),
    )
