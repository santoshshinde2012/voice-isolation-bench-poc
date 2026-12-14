"""Validate the benchmark form and stage its files for the synchronous picker."""

from __future__ import annotations

import errno
import math
import shutil
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile
from starlette.requests import Request
from starlette.types import Message

from vibench.app.web.models import Catalog, KrispSelection, PickCommand
from vibench.datasets.user_folder import AUDIO_SUFFIXES, InputError, recording_id

MAX_UPLOAD_BYTES = 40 * 1024 * 1024
# Leave room for the transcript field (up to 1 MB), form fields and multipart framing.
_MAX_FORM_BYTES = MAX_UPLOAD_BYTES + 2 * 1024 * 1024
_TOO_LARGE = "Upload is larger than 40 MB."


def krisp_selection(value: object, catalog: Catalog) -> KrispSelection:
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
            raise InputError("Krisp availability changed. Reload the workspace and choose again.")
        return "auto"
    if mode == "auto":
        return "auto"
    raise InputError("Choose auto, live, published, cached, or off for Krisp.")


def _number(value: object, label: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(str(value))
    except ValueError:
        number = math.nan
    if not math.isfinite(number) or number < 0:
        raise InputError(f"Enter a number greater than or equal to zero for {label.lower()}.")
    return number


def _command(form: FormData, catalog: Catalog) -> PickCommand:
    network = str(form.get("network") or "")
    if network and network not in {profile.id for profile in catalog.networks}:
        raise InputError("Choose a hosting network from the available options.")
    return PickCommand(
        budget_ms=_number(form.get("budget_ms"), "Latency limit"),
        scenario=str(form.get("scenario") or "any"),
        telephony=str(form.get("telephony") or "").lower() in {"1", "true", "yes", "on"},
        monthly_hours=_number(form.get("monthly_hours"), "Monthly audio hours"),
        compliance=[str(item) for item in form.getlist("compliance")],
        network=network,
        transcripts=str(form.get("transcripts") or ""),
        krisp=krisp_selection(form.get("krisp"), catalog),
    )


def _stage(form: FormData, directory: Path, max_recordings: int | None) -> list[Path]:
    uploads = [item for item in form.getlist("files") if isinstance(item, UploadFile)]
    if sum(upload.size or 0 for upload in uploads) > MAX_UPLOAD_BYTES:
        raise InputError(_TOO_LARGE)
    paths: list[Path] = []
    stems: set[str] = set()
    names: set[tuple[str, str]] = set()
    for upload in uploads:
        filename = Path(upload.filename or "")
        stem = recording_id(filename)
        suffix = filename.suffix.lower()
        dest = directory / filename.name
        if (stem, suffix) in names:
            raise InputError(f"More than one uploaded file is named {dest.name!r}.")
        names.add((stem, suffix))
        if suffix in AUDIO_SUFFIXES:
            # Saved playback and transcript comparisons use the stem as the file ID.
            if stem in stems:
                raise InputError("Give each recording a unique name before its extension.")
            stems.add(stem)
            if max_recordings is not None and len(stems) > max_recordings:
                raise InputError(f"Use at most {max_recordings} recordings per benchmark.")
        elif suffix not in {".txt", ".json"}:
            raise InputError("Use WAV, FLAC, OGG or MP3 recordings and TXT or JSON sidecars.")
        try:
            with dest.open("xb") as handle:
                shutil.copyfileobj(upload.file, handle)
        except FileExistsError:
            raise InputError(f"More than one uploaded file is named {dest.name!r}.") from None
        except OSError as exc:
            if exc.errno == errno.ENAMETOOLONG:
                raise InputError("Shorten the uploaded file name and try again.") from None
            raise
        paths.append(dest)
    if not stems:
        raise InputError("Upload at least one recording, or pick a sample.")
    return paths


@asynccontextmanager
async def staged_uploads(
    request: Request, catalog: Catalog
) -> AsyncIterator[tuple[list[Path], PickCommand]]:
    # Bound the body as it arrives, before the parser can spool an unbounded file to disk.
    received = 0

    async def receive() -> Message:
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b""))
        if received > _MAX_FORM_BYTES:
            raise InputError(_TOO_LARGE)
        return message

    with tempfile.TemporaryDirectory(
        prefix="vibench-upload-", ignore_cleanup_errors=True
    ) as staging:
        async with Request(request.scope, receive=receive).form() as form:
            command = _command(form, catalog)
            paths = await run_in_threadpool(_stage, form, Path(staging), catalog.max_recordings)
        yield paths, command
