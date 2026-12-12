"""Starlette application: JSON API plus the built static frontend.

Routes validate and delegate. They do not score audio or call a paid isolation API.
"""

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any, cast

from starlette.applications import Starlette
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ExceptionHandler

from vibench.app.web.catalog import catalog_from_config
from vibench.app.web.errors import RunNotFoundError
from vibench.app.web.models import APIModel, Catalog, PickCommand
from vibench.app.web.paths import demo_dir, dist_dir
from vibench.app.web.picker_adapter import PickerPort, ServicePicker
from vibench.app.web.repository import CompositeRunStore, RunStore, SavedRunStore, StaticDemoStore
from vibench.datasets.user_folder import InputError
from vibench.picker.service import PickerService

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 40 * 1024 * 1024


def _dump(model: APIModel) -> JSONResponse:
    return JSONResponse(model.model_dump(by_alias=True, mode="json"))


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def _form_bool(value: object) -> bool:
    return str(value or "").lower() in {"1", "true", "yes", "on"}


def create_app(
    *,
    store: RunStore,
    picker: PickerPort,
    catalog: Catalog,
    dist: Path | None,
) -> Starlette:
    """Build the ASGI app. Pass fakes in tests; :func:`create_service_app` wires the real ones."""

    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "mode": "live"})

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

    async def preset(request: Request) -> JSONResponse:
        document = picker.run_preset(str(request.path_params["name"]))
        return _dump(document)

    async def create_run(request: Request) -> JSONResponse:
        form = await request.form()
        uploads = [item for item in form.getlist("files") if isinstance(item, UploadFile)]
        if not uploads:
            return _error(400, "Upload at least one recording, or pick a sample.")
        command = PickCommand(
            budget_ms=_optional_float(form.get("budget_ms")),
            scenario=str(form.get("scenario") or "any"),
            telephony=_form_bool(form.get("telephony")),
            monthly_hours=_optional_float(form.get("monthly_hours")),
            compliance=[str(item) for item in form.getlist("compliance")],
            network=str(form.get("network") or ""),
            transcripts=str(form.get("transcripts") or ""),
        )
        staging = Path(tempfile.mkdtemp(prefix="vibench-upload-"))
        paths: list[Path] = []
        try:
            total = 0
            for upload in uploads:
                name = Path(upload.filename or "audio.wav").name
                if not name or name in {".", ".."}:
                    return _error(400, "Upload file names must be plain file names.")
                payload = await upload.read()
                total += len(payload)
                if total > MAX_UPLOAD_BYTES:
                    return _error(400, "Upload is larger than 40 MB.")
                dest = staging / name
                dest.write_bytes(payload)
                paths.append(dest)
            document = picker.run_uploads(paths, command)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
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
        return _error(500, f"{type(exc).__name__}: {exc}")

    routes: list[Route | Mount] = [
        Route("/api/health", health),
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
    return create_app(
        store=store,
        picker=ServicePicker(service),
        catalog=catalog_from_config(service.cfg),
        dist=dist_dir() if dist is None else dist,
    )
