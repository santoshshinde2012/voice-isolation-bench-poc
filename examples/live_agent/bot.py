"""Optional browser runner and reusable voice-agent pipeline for WebRTC or phone."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from pipecat.audio.filters.base_audio_filter import BaseAudioFilter
from pipecat.audio.turn.base_turn_analyzer import BaseTurnAnalyzer
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import ErrorFrame, TTSSpeakFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    AssistantTurnStoppedMessage,
    LLMAssistantAggregator,
    LLMContextAggregatorPair,
    LLMUserAggregator,
    LLMUserAggregatorParams,
    UserTurnMessageAddedMessage,
)
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.runner.types import RunnerArguments, SmallWebRTCRunnerArguments
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.openai.stt import OpenAIRealtimeSTTService
from pipecat.services.openai.tts import OpenAIRealtimeTTSService
from pipecat.transports.base_transport import BaseTransport
from pipecat.turns.user_start import VADUserTurnStartStrategy
from pipecat.turns.user_stop import TurnAnalyzerUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from pipecat.workers.runner import WorkerRunner

from vibench.calls.repository import SQLiteCallStore, call_database_path

from .config import AgentConfig, load_config
from .krisp_cloud import CloudIsolationInput, cloud_config
from .prompts import CALL_INTAKE_PROMPT
from .routing import IsolatedTurnInput, IsolationInput

DEFAULT_PROMPT = (
    "You are a voice assistant demonstrating call quality. Give brief, natural replies. "
    "Use plain spoken language. Never claim to have performed external actions."
)
DEFAULT_GREETING = "Hi. How can I help?"
_BROWSER_END_REQUESTS: dict[str, asyncio.Event] = {}

TranscriptSink = Callable[[str, str], Awaitable[None]]
KrispBackend = Literal["viva", "cloud"]


@dataclass(frozen=True)
class SpeechServices:
    """New processor instances for a single call. Tests can supply local substitutes."""

    stt: FrameProcessor
    llm: FrameProcessor
    tts: FrameProcessor


def build_services(config: AgentConfig, system_prompt: str) -> SpeechServices:
    """Compose the OpenAI provider adapters without coupling them to the transport."""

    return SpeechServices(
        stt=OpenAIRealtimeSTTService(
            api_key=config.openai_api_key,
            # Keep endpointing and interruptions on the selected VAD path.
            turn_detection=False,
            should_interrupt=False,
            audio_passthrough=True,
            settings=OpenAIRealtimeSTTService.Settings(
                model=config.openai_stt_model,
                language=None,
                noise_reduction=None,
            ),
        ),
        llm=OpenAILLMService(
            api_key=config.openai_api_key,
            settings=OpenAILLMService.Settings(
                model=config.openai_model,
                system_instruction=system_prompt,
                extra={"reasoning_effort": "none"} if config.openai_model == "gpt-6-luna" else {},
            ),
        ),
        tts=OpenAIRealtimeTTSService(
            api_key=config.openai_api_key,
            settings=OpenAIRealtimeTTSService.Settings(
                model=config.openai_tts_model,
                voice=config.openai_voice,
            ),
        ),
    )


def select_krisp_backend() -> KrispBackend:
    """Choose the configured isolation backend for a new call."""

    backend = os.getenv("VIBENCH_KRISP_BACKEND", "").strip() or "auto"
    if backend == "viva":
        return "viva"
    if backend == "cloud":
        return "cloud"
    if backend != "auto":
        raise ValueError("VIBENCH_KRISP_BACKEND must be auto, viva, or cloud.")
    viva_key = bool(os.getenv("KRISP_VIVA_API_KEY", "").strip())
    viva_model = bool(os.getenv("KRISP_VIVA_FILTER_MODEL_PATH", "").strip())
    if viva_key != viva_model:
        raise ValueError(
            "Set both KRISP_VIVA_API_KEY and KRISP_VIVA_FILTER_MODEL_PATH, "
            "or explicitly select VIBENCH_KRISP_BACKEND=cloud."
        )
    if viva_key and viva_model:
        return "viva"
    if os.getenv("KRISP_API_KEY", "").strip():
        return "cloud"
    raise ValueError("Set KRISP_API_KEY for Krisp Cloud or configure the Krisp VIVA SDK.")


def build_krisp_filter() -> BaseAudioFilter:
    """Load the vendor wheel only for modes that use VIVA isolation."""

    try:
        from pipecat.audio.filters.krisp_viva_filter import KrispVivaFilter
    except ImportError as exc:
        raise ValueError("Install the Krisp VIVA wheel in the live-agent environment.") from exc
    model = _krisp_model_path("KRISP_VIVA_FILTER_MODEL_PATH")
    if os.getenv("KRISP_VIVA_TTS_MODEL_PATH", "").strip():
        _krisp_model_path("KRISP_VIVA_TTS_MODEL_PATH")
    if not os.getenv("KRISP_VIVA_API_KEY", "").strip():
        raise ValueError("Set KRISP_VIVA_API_KEY to your VIVA SDK credential.")
    try:
        return KrispVivaFilter(model_path=model)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ValueError("Check the Krisp VIVA model paths and SDK installation.") from exc


def _krisp_model_path(variable: str) -> str:
    model = os.getenv(variable, "").strip()
    if not model or Path(model).suffix != ".kef" or not Path(model).is_file():
        raise ValueError(f"Set {variable} to an existing .kef model.")
    return model


def _build_krisp_turn(sample_rate: int) -> BaseTurnAnalyzer:
    from pipecat.audio.turn.krisp_viva_turn import KrispVivaTurn

    model = _krisp_model_path("KRISP_VIVA_TURN_MODEL_PATH")
    try:
        return KrispVivaTurn(model_path=model, sample_rate=sample_rate)
    except RuntimeError as exc:
        raise ValueError(
            f"Krisp VIVA could not start turn detection at {sample_rate} Hz. Check the TTv3 model."
        ) from exc


async def validate_krisp(sample_rate: int) -> None:
    """Validate isolation configuration without opening a paid Cloud session."""

    if select_krisp_backend() == "cloud":
        cloud_config(sample_rate)
        return
    audio_filter = build_krisp_filter()
    try:
        await audio_filter.start(sample_rate)
    except RuntimeError as exc:
        raise ValueError(
            f"Krisp VIVA could not open a {sample_rate} Hz session. Check the SDK key and model."
        ) from exc
    finally:
        await audio_filter.stop()
    if os.getenv("KRISP_VIVA_TURN_MODEL_PATH", "").strip():
        turn_analyzer = _build_krisp_turn(sample_rate)
        await turn_analyzer.cleanup()


async def run_agent(
    transport: BaseTransport,
    config: AgentConfig,
    *,
    on_transcript: TranscriptSink | None = None,
    services: SpeechServices | None = None,
    audio_filter: BaseAudioFilter | None = None,
    audio_in_sample_rate: int = 16000,
    audio_out_sample_rate: int = 24000,
    idle_timeout_secs: float | None = 300,
    system_prompt: str = DEFAULT_PROMPT,
    greeting: str = DEFAULT_GREETING,
    wait_for_client_ready: bool = False,
    end_requested: asyncio.Event | None = None,
) -> None:
    """Run one isolated session. The transport owns signaling and each call owns its context."""

    services = services or build_services(config, system_prompt)
    upstream: list[FrameProcessor] = [transport.input()]
    after_stt: list[FrameProcessor] = []
    use_viva_turn = False
    if config.mode != "raw":
        split = config.mode == "split"
        backend = "viva" if audio_filter is not None else select_krisp_backend()
        use_viva_turn = backend == "viva" and bool(
            os.getenv("KRISP_VIVA_TURN_MODEL_PATH", "").strip()
        )
        if backend == "cloud":
            upstream.append(CloudIsolationInput(cloud_config(audio_in_sample_rate), split=split))
        else:
            upstream.append(IsolationInput(audio_filter or build_krisp_filter(), split=split))
        if split:
            after_stt.append(IsolatedTurnInput())

    vad = SileroVADAnalyzer()
    if use_viva_turn:
        turn_analyzer = _build_krisp_turn(audio_in_sample_rate)
    else:
        turn_analyzer = LocalSmartTurnAnalyzerV3()

    context = LLMContext()
    user, assistant = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=vad,
            user_turn_strategies=UserTurnStrategies(
                start=[VADUserTurnStartStrategy()],
                stop=[TurnAnalyzerUserTurnStopStrategy(turn_analyzer=turn_analyzer)],
            ),
        ),
    )
    if on_transcript is not None:

        @user.event_handler("on_user_turn_message_added")
        async def user_transcript(
            _user: LLMUserAggregator, message: UserTurnMessageAddedMessage
        ) -> None:
            if text := message.content.strip():
                await on_transcript("user", text)

        @assistant.event_handler("on_assistant_turn_stopped")
        async def assistant_transcript(
            _assistant: LLMAssistantAggregator, message: AssistantTurnStoppedMessage
        ) -> None:
            # OpenAI TTS has no word timing to establish the audible portion of a cut-off turn.
            if not message.interrupted and (text := message.content.strip()):
                await on_transcript("assistant", text)

    worker = PipelineWorker(
        Pipeline(
            [
                *upstream,
                services.stt,
                *after_stt,
                user,
                services.llm,
                services.tts,
                transport.output(),
                assistant,
            ]
        ),
        params=PipelineParams(
            audio_in_sample_rate=audio_in_sample_rate,
            audio_out_sample_rate=audio_out_sample_rate,
            enable_metrics=True,
        ),
        enable_rtvi=wait_for_client_ready,
        idle_timeout_secs=idle_timeout_secs,
        processor_unusable_policy=ProcessorUnusablePolicy.CANCEL,
    )
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)

    greeted = False
    failed = False

    @worker.event_handler("on_pipeline_error")
    async def pipeline_error(_worker: PipelineWorker, frame: ErrorFrame) -> None:
        nonlocal failed
        failed |= frame.fatal or (frame.processor is not None and not frame.processor.is_usable)

    async def greet() -> None:
        nonlocal greeted
        if greeted or not greeting:
            return
        greeted = True
        await worker.queue_frames([TTSSpeakFrame(greeting)])

    # SmallWebRTC's client performs the RTVI handshake. A phone socket has no RTVI client.
    if wait_for_client_ready:

        @worker.rtvi.event_handler("on_client_ready")
        async def browser_ready(_rtvi: object) -> None:
            await greet()
    else:

        @transport.event_handler("on_client_connected")
        async def caller_ready(_transport: object, _client: object) -> None:
            await greet()

    @transport.event_handler("on_client_disconnected")
    async def disconnected(_transport: object, _client: object) -> None:
        await runner.cancel()

    async def end_on_request(request: asyncio.Event) -> None:
        await request.wait()
        await runner.cancel()

    end_task = asyncio.create_task(end_on_request(end_requested)) if end_requested else None
    try:
        await runner.run()
    finally:
        if end_task is not None:
            end_task.cancel()
            with suppress(asyncio.CancelledError):
                await end_task
    if failed:
        raise RuntimeError("The audio pipeline could not continue.")


async def bot(runner_args: RunnerArguments) -> None:
    """Run a browser call and finalize its transcript and notes in the workspace."""

    from pipecat.runner.utils import create_transport
    from pipecat.transports.base_transport import TransportParams

    from .openai_notes import create_notes
    from .recording import store_call

    if not isinstance(runner_args, SmallWebRTCRunnerArguments):
        raise ValueError("The browser agent requires a SmallWebRTC session.")
    try:
        call_id = str(UUID(runner_args.session_id or ""))
    except ValueError:
        call_id = str(uuid4())
    config = load_config()
    connection = runner_args.webrtc_connection
    if call_id in _BROWSER_END_REQUESTS:
        await connection.disconnect()
        return
    end_requested = _BROWSER_END_REQUESTS[call_id] = asyncio.Event()
    store = SQLiteCallStore(call_database_path())

    async def run(on_transcript: TranscriptSink) -> None:
        if end_requested.is_set():
            return
        transport = await create_transport(
            runner_args,
            {"webrtc": lambda: TransportParams(audio_in_enabled=True, audio_out_enabled=True)},
        )
        await run_agent(
            transport,
            config,
            on_transcript=on_transcript,
            system_prompt=CALL_INTAKE_PROMPT,
            idle_timeout_secs=runner_args.pipeline_idle_timeout_secs,
            wait_for_client_ready=True,
            end_requested=end_requested,
        )

    try:
        await asyncio.to_thread(store.initialize)
        async with create_notes(config) as summarize:
            await store_call(store, call_id, summarize, run)
    finally:
        _BROWSER_END_REQUESTS.pop(call_id, None)
        if connection.pc.connectionState != "closed":
            await connection.disconnect()


def serve_browser() -> None:
    """Expose the bundled client and a health probe on the local Pipecat runner."""

    from fastapi import Request, Response
    from fastapi.responses import JSONResponse
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    try:
        config = load_config()
        if config.mode != "raw":
            asyncio.run(validate_krisp(16000))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    # Pipecat's CLI loads .env with override=True. Preserve the selected mode and keys.
    dotenv_disabled = os.environ.get("PYTHON_DOTENV_DISABLED")
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    try:
        from pipecat.runner.run import app, main
    finally:
        if dotenv_disabled is None:
            os.environ.pop("PYTHON_DOTENV_DISABLED", None)
        else:
            os.environ["PYTHON_DOTENV_DISABLED"] = dotenv_disabled

    @app.get("/vibench-health")
    async def health() -> dict[str, str]:
        return {"service": "vibench-live-agent", "mode": config.mode}

    @app.post("/vibench-end/{session_id}", status_code=204)
    async def end_browser_call(session_id: UUID) -> None:
        end_requested = _BROWSER_END_REQUESTS.get(str(session_id))
        if end_requested is not None:
            end_requested.set()

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def restrict_browser_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        origin = request.headers.get("origin")
        expected = f"{request.url.scheme}://{request.headers.get('host')}"
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and origin and origin != expected:
            return JSONResponse({"detail": "Use the agent's local browser client."}, 403)
        return await call_next(request)

    main()


if __name__ == "__main__":
    serve_browser()
