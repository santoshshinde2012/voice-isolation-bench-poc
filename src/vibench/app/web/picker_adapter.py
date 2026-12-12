"""Turn picker use-cases into run documents. The HTTP routes depend on this port, not the engine."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from vibench.app.web.models import PickCommand, RunDocument
from vibench.app.web.presenter import present_run
from vibench.app.web.repository import ApiLinks
from vibench.picker.service import PickerService, make_request, parse_pasted_transcripts


class PickerPort(Protocol):
    """Start a pick. Implementations own the engine; callers only see a document."""

    def run_preset(self, name: str) -> RunDocument: ...

    def run_uploads(self, files: Sequence[Path], command: PickCommand) -> RunDocument: ...


class ServicePicker:
    """:class:`PickerPort` backed by :class:`PickerService`."""

    def __init__(self, service: PickerService) -> None:
        self._service = service

    def run_preset(self, name: str) -> RunDocument:
        saved = self._service.pick_preset(name)
        return present_run(saved, ApiLinks(str(saved.meta["run_id"])))

    def run_uploads(self, files: Sequence[Path], command: PickCommand) -> RunDocument:
        request = make_request(
            command.budget_ms,
            command.scenario,
            command.telephony,
            command.monthly_hours,
            command.compliance,
            command.network,
        )
        saved = self._service.pick_uploads(
            files,
            request,
            transcripts=parse_pasted_transcripts(command.transcripts),
        )
        return present_run(saved, ApiLinks(str(saved.meta["run_id"])))
