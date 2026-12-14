"""Process entry for ``vibench app``. Binds the ASGI app and serves it with uvicorn."""

from __future__ import annotations

import logging

from vibench.app.web.http import create_service_app
from vibench.live_agent import agent_ports
from vibench.picker.service import PickerService

log = logging.getLogger(__name__)


def serve(service: PickerService, host: str, port: int) -> None:
    """Listen until the process is stopped. Does not call a paid isolation API on its own."""
    import uvicorn

    agent_ports()  # Validate overrides before serving discovery and signaling requests.
    service.runs_dir.mkdir(parents=True, exist_ok=True)
    app = create_service_app(service)
    log.info("picker web app", extra={"url": f"http://{host}:{port}"})
    uvicorn.run(app, host=host, port=port, log_level="info")
