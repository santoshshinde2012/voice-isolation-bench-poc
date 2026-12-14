"""JSON API and presenter tests. They replay fixtures and never call a paid isolation API."""

from __future__ import annotations

import json
import wave
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event

import pytest
from starlette.testclient import TestClient

from vibench.app.web import uploads
from vibench.app.web.catalog import catalog_from_config
from vibench.app.web.http import create_app
from vibench.app.web.models import Catalog, KrispSelection, PickCommand, RunDocument
from vibench.app.web.paths import demo_dir
from vibench.app.web.presenter import present_run
from vibench.app.web.repository import ApiLinks, StaticDemoStore
from vibench.config import load_config
from vibench.datasets.user_folder import InputError
from vibench.live_agent import SignalAgent, discover_agent_modes, signal_agent
from vibench.picker.service import SavedRun

ROOT = Path(__file__).resolve().parents[1]


def _links() -> ApiLinks:
    return ApiLinks("r1")


def _run(folder: Path) -> SavedRun:
    meta = {
        "run_id": "r1",
        "created": "2026-12-01T00:00:00Z",
        "scenario": "phone",
        "budget_ms": 100.0,
        "telephony_check": True,
        "monthly_hours": 500.0,
        "headline": "Recommended: DFN, split.",
        "reasons": ["because"],
        "caveats": ["small"],
        "advice": [
            {
                "level": "warn",
                "code": "telephony",
                "title": "Bypass on 8 kHz telephony",
                "text": "t",
            },
            {
                "level": "info",
                "code": "sample_size",
                "title": "Small sample (2 files)",
                "text": "s",
            },
            {"level": "ok", "code": "onset", "title": "Turn onsets intact", "text": "o"},
        ],
        "best": {
            "option": "deepfilternet",
            "label": "DFN",
            "placement": "split",
            "score": "0.810",
            "wer_pct": "13.48",
            "false_barge_ins_per_min": "1.76",
            "bystander_per_min": "1.76",
            "latency_ms": "41",
        },
        "options": {"raw": "Raw", "deepfilternet": "DFN"},
        "inputs": [{"file": "a.wav"}, {"file": "b.wav"}],
        "audio": {"a": {"raw": "audio/a/raw.wav", "deepfilternet": "audio/a/deepfilternet.wav"}},
        "diffs": {
            "a": [
                {
                    "config_id": "raw/none",
                    "label": "Raw",
                    "tokens": [["ok", "hi"], ["bystander", "tv"]],
                    "counts": {"bystander": 1},
                }
            ]
        },
        "telephony": {
            "bypass": True,
            "summary": [{"rank": "1", "label": "Raw", "placement": "none"}],
        },
        "sweeps": [{"label": "DFN", "threshold": "0.35", "miss_pct": "4", "cost": "9"}],
        "costs": [
            {"name": "DFN", "kind": "local", "rtf": "0.05", "cores": "0.33", "usd_per_month": ""},
            {
                "name": "Cloud",
                "kind": "api",
                "rtf": "",
                "cores": "",
                "usd_per_month": "300.06",
                "note": "list",
            },
        ],
        "plan": {
            "isolation": {
                "option": "deepfilternet",
                "label": "DFN",
                "placement_meaning": "split path meaning",
                "comfort_noise_dbfs": -60,
                "bypass_on_8khz_telephony": False,
            },
            "vad": {
                "input": "isolated",
                "threshold": 0.5,
                "min_silence_ms": 200,
                "min_speech_ms": 100,
                "speech_pad_ms": 30,
            },
            "stt": {"input": "raw", "vad_filter": True},
            "notes": ["because"],
        },
        "enterprise": {
            "network": "us_hosted",
            "network_label": "Agent hosted in a US region",
            "requirements": ["hipaa"],
            "recommended": "deepfilternet",
            "recommendation": "Best fit: DFN.",
            "latency": [
                {
                    "label": "DFN",
                    "algorithmic_ms": 40,
                    "compute_p50_ms": 1,
                    "compute_p95_ms": 1.5,
                    "network_p50_ms": 0,
                    "network_p95_ms": 0,
                    "total_p50_ms": 41,
                    "total_p95_ms": 41.5,
                    "budget_share_pct": {"300": 14, "500": 8},
                    "verdict": {"status": "pass", "note": "inside 300 ms"},
                }
            ],
            "capacity": [],
            "compliance": [],
            "scorecards": [
                {
                    "deployment": "deepfilternet",
                    "label": "DFN",
                    "overall": "pass",
                    "dims": {
                        name: {"status": "pass", "note": "ok"}
                        for name in (
                            "Quality",
                            "Latency",
                            "Scale and cost",
                            "Compliance",
                            "Reliability",
                            "Integration",
                        )
                    },
                }
            ],
            "assumptions": ["planning"],
            "sources": [],
        },
    }
    summary = [
        {
            "rank": "1",
            "option": "deepfilternet",
            "label": "DFN",
            "placement": "split",
            "score": "0.810",
            "wer_pct": "13.48",
            "false_barge_ins_per_min": "1.76",
            "bystander_per_min": "1.76",
            "latency_ms": "41",
        },
        {
            "rank": "2",
            "option": "raw",
            "label": "Raw",
            "placement": "none",
            "score": "0.400",
            "wer_pct": "26.33",
            "false_barge_ins_per_min": "3.53",
            "bystander_per_min": "79.36",
            "latency_ms": "0",
        },
        {
            "rank": "",
            "option": "noisereduce",
            "label": "nr",
            "placement": "split",
            "wer_pct": "30",
            "latency_ms": "2012",
            "bystander_per_min": "10",
            "false_barge_ins_per_min": "1",
            "excluded_reason": "over the latency budget",
        },
    ]
    (folder / "summary.csv").write_text("rank,option\n", encoding="utf-8")
    return SavedRun(folder, meta, summary)


def test_presenter_builds_kpis_architecture_and_chart_groups(tmp_path: Path) -> None:
    (tmp_path / "pipecat_pipeline.py").write_text("SECRET_SOURCE = 1\n")
    document = present_run(_run(tmp_path), _links())
    payload = json.loads(document.model_dump_json(by_alias=True))
    assert payload["kpis"][0]["tone"] == "good"
    assert "26.33" in payload["kpis"][0]["delta"]
    assert payload["kpis"][3]["delta"] == "Within 100 ms budget"
    assert payload["architecture"]["steps"][0]["title"] == "Caller"
    assert len(payload["architecture"]["steps"]) == 5
    assert "pipecat_pipeline.py" in payload["architecture"]["downloads"]
    assert "SECRET_SOURCE" not in document.model_dump_json()
    groups = {point["id"]: point["group"] for point in payload["points"]}
    assert groups["deepfilternet/split"] == "recommended"
    assert groups["raw/none"] == "raw"
    assert groups["noisereduce/split"] == "excluded"
    assert payload["points"][2]["latencyChart"] is False
    assert payload["insightPills"][0]["level"] == "warn"
    assert "Turn onsets intact" not in {pill["title"] for pill in payload["insightPills"]}
    assert payload["costs"]["cards"][1]["value"] == "0.33"
    assert payload["costs"]["cards"][1]["unit"] == "vCPU at peak"
    assert payload["listen"][0]["players"][0]["role"] == "raw"
    assert payload["form"] == {
        "budgetMs": 100.0,
        "scenario": "phone",
        "telephony": True,
        "monthlyHours": 500.0,
        "compliance": ["hipaa"],
        "network": "us_hosted",
    }
    assert "NaN" not in document.model_dump_json()
    bare = _run(tmp_path)
    bare.meta["budget_ms"] = None
    bare.meta["monthly_hours"] = None
    bare.meta["telephony_check"] = None
    bare.meta["scenario"] = None
    form = present_run(bare, _links()).form
    assert form.budget_ms == 0.0
    assert form.scenario == "any"
    assert form.telephony is False
    assert form.monthly_hours == 0.0


def test_shipped_demo_matches_the_contract_and_catalog() -> None:
    demo = demo_dir()
    document = RunDocument.model_validate_json((demo / "runs" / "enterprise-demo.json").read_text())
    assert document.voice_budget_ms == 300
    assert document.hero is not None and document.hero.score == 0.912
    assert len(document.kpis) == 4
    assert len(document.architecture.steps) == 5 if document.architecture else 0
    assert any(bar.total_p95_ms > 300 for bar in document.latency_bars)
    catalog = Catalog.model_validate_json((demo / "catalog.json").read_text())
    live = catalog_from_config(load_config(ROOT / "configs" / "default.yaml"))
    assert catalog.model_dump() == live.model_dump()
    assert (demo / "audio" / "call-01" / "raw.wav").is_file()


class _Picker:
    def __init__(self, document: RunDocument) -> None:
        self.document = document
        self.presets: list[str] = []
        self.files: list[str] = []
        self.selections: list[KrispSelection] = []

    def run_preset(self, name: str, krisp: KrispSelection = "auto") -> RunDocument:
        if name != "mixed":
            raise InputError(f"unknown demo preset {name!r}")
        self.presets.append(name)
        self.selections.append(krisp)
        return self.document

    def run_uploads(self, files: list[Path], command: PickCommand) -> RunDocument:
        if command.scenario not in {"any", "phone", "call_center", "open_office"}:
            raise InputError("scenario must be one of the known names")
        self.files = [path.name for path in files]
        self.selections.append(command.krisp)
        return self.document


def _client(
    tmp_path: Path,
    picker: _Picker,
    *,
    raise_server_exceptions: bool = True,
    krisp_status: str = "disabled",
    live_agents: Callable[[], dict[str, str]] = discover_agent_modes,
    live_signal: SignalAgent = signal_agent,
    local: bool = False,
) -> TestClient:
    tiny = Catalog.model_validate(
        {
            "presets": [{"name": "mixed", "label": "Mixed demo", "detail": "mixed"}],
            "scenarios": [{"id": "phone", "label": "Phone calls"}],
            "compliance": [{"id": "hipaa", "label": "HIPAA"}],
            "networks": [{"id": "us_hosted", "label": "US"}],
            "defaultNetwork": "us_hosted",
            "defaultMonthlyHours": 0,
            "voiceBudgetMs": 300,
            "krisp": {"status": krisp_status, "model": "VIVA-tel"},
        }
    )
    app = create_app(
        store=StaticDemoStore(demo_dir()),
        picker=picker,
        catalog=tiny,
        dist=tmp_path,
        live_agents=live_agents,
        live_signal=live_signal,
    )
    if local:
        return TestClient(
            app,
            base_url="http://127.0.0.1:7863",
            client=("127.0.0.1", 30000),
            raise_server_exceptions=raise_server_exceptions,
        )
    return TestClient(app, raise_server_exceptions=raise_server_exceptions)


def test_live_agent_status_advertises_local_workers_without_starting_a_call(tmp_path: Path) -> None:
    doc = present_run(_run(tmp_path), _links())
    modes = {"raw": "http://127.0.0.1:7862/client/"}
    client = _client(tmp_path, _Picker(doc), live_agents=lambda: modes)

    response = client.get("http://127.0.0.1/api/live-agent")
    assert response.json() == {"available": True, "modeUrls": modes}
    assert response.headers["Cache-Control"] == "no-store"
    assert not client.get("/api/live-agent").json()["available"]


def test_live_agent_only_relays_local_session_signaling(tmp_path: Path) -> None:
    doc = present_run(_run(tmp_path), _links())
    calls = []
    session = "c67d5538-56ec-4c9c-8cd6-ff439e6cbda5"

    def relay(mode, operation, session_id, data):
        calls.append((mode, operation, session_id, data))
        return (204, b"") if operation == "end" else (200, b'{"ok":true}')

    client = _client(tmp_path, _Picker(doc), live_signal=relay, local=True)
    root = "/api/live-agent/isolated"
    offer = f"{root}/sessions/{session}/api/offer"
    assert (
        client.post(f"{root}/start", headers={"Origin": "https://example.com"}).status_code == 403
    )
    assert client.post("/api/live-agent/invalid/start").status_code == 404
    assert client.post(f"{root}/sessions/invalid/api/offer", json={}).status_code == 404
    assert client.post(offer, content=b"not json").status_code == 415
    assert not calls
    assert client.post(f"{root}/start", json={"transport": "webrtc"}).json() == {"ok": True}
    assert client.post(offer, json={"sdp": "test fixture"}).status_code == 200
    assert client.patch(offer, json={"candidates": []}).status_code == 200
    assert client.post(f"{root}/sessions/{session}/end").status_code == 204
    assert [params[:3] for params in calls] == [
        ("isolated", "start", ""),
        ("isolated", "offer", session),
        ("isolated", "ice", session),
        ("isolated", "end", session),
    ]
    assert json.loads(calls[1][3]) == {"sdp": "test fixture"}


def test_api_serves_health_catalog_and_demo_without_a_backend_engine(tmp_path: Path) -> None:
    document = RunDocument.model_validate_json(
        (demo_dir() / "runs" / "enterprise-demo.json").read_text()
    )
    client = _client(tmp_path, _Picker(document))
    assert client.get("/api/health").json() == {"ok": True, "mode": "live"}
    listed = client.get("/api/runs").json()
    assert listed[0]["id"] == "enterprise-demo"
    body = client.get("/api/runs/enterprise-demo").json()
    assert body["hero"]["label"] == "Krisp Voice Isolation"
    missing = client.get("/api/runs/does-not-exist")
    assert missing.status_code == 404
    audio = client.get("/api/runs/enterprise-demo/audio/call-01/raw")
    assert audio.status_code == 200
    assert audio.content[:4] == b"RIFF"
    blocked = client.get("/api/runs/enterprise-demo/audio/..%2F..%2Fetc/passwd")
    assert blocked.status_code == 404
    report = client.get("/api/runs/enterprise-demo/downloads/report.md")
    assert report.status_code == 200
    assert b"Krisp API" not in report.content or b"does not call" in report.content


def test_upload_and_preset_validate_before_any_model_load(tmp_path: Path) -> None:
    document = present_run(_run(tmp_path), _links())
    picker = _Picker(document)
    client = _client(tmp_path, picker)
    empty = client.post("/api/runs", data={"scenario": "phone"})
    assert empty.status_code == 400
    assert picker.files == []
    wav = tmp_path / "call.wav"
    with wave.open(str(wav), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * 160)
    ok = client.post(
        "/api/runs",
        data={"scenario": "phone", "budget_ms": "100", "telephony": "true"},
        files={"files": ("call.wav", wav.read_bytes(), "audio/wav")},
    )
    assert ok.status_code == 200
    assert picker.files == ["call.wav"]
    bad = client.post("/api/presets/nope")
    assert bad.status_code == 400
    assert "unknown demo preset" in bad.json()["error"]
    good = client.post("/api/presets/mixed")
    assert good.status_code == 200
    assert picker.presets == ["mixed"]


@pytest.mark.parametrize(
    ("second_name", "error"),
    [
        ("another-folder/demo.wav", "uploaded file is named 'demo.wav'"),
        ("Demo.mp3", "Give each recording a unique name"),
    ],
)
def test_upload_rejects_duplicate_names_before_the_picker_runs(
    tmp_path: Path, second_name: str, error: str
) -> None:
    picker = _Picker(present_run(_run(tmp_path), _links()))
    client = _client(tmp_path, picker)
    response = client.post(
        "/api/runs",
        files=[
            ("files", ("demo.wav", b"first")),
            ("files", (second_name, b"second")),
        ],
    )
    assert response.status_code == 400
    assert error in response.json()["error"]
    assert picker.files == []


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("budget_ms", "unknown", "Latency limit"),
        ("budget_ms", "NaN", "Latency limit"),
        ("budget_ms", "-1", "Latency limit"),
        ("monthly_hours", "1e999", "Monthly audio hours"),
        ("monthly_hours", "-1", "Monthly audio hours"),
        ("network", "unknown", "hosting network"),
    ],
)
def test_invalid_form_values_cannot_launch_a_run(tmp_path, field, value, error):
    picker = _Picker(present_run(_run(tmp_path), _links()))
    client = _client(tmp_path, picker)
    response = client.post(
        "/api/runs", data={field: value}, files={"files": ("demo.wav", b"sample")}
    )
    assert response.status_code == 400
    assert error.lower() in response.json()["error"].lower()
    assert not picker.files


@pytest.mark.parametrize("name", ["...wav", "unsupported.zip", "only-transcript.txt"])
def test_unusable_uploads_do_not_reach_the_picker(tmp_path, name):
    picker = _Picker(present_run(_run(tmp_path), _links()))
    response = _client(tmp_path, picker).post("/api/runs", files={"files": (name, b"sample")})
    assert response.status_code == 400
    assert not picker.files


def test_staging_caps_files_and_multipart_body_before_dispatch(tmp_path, monkeypatch):
    picker = _Picker(present_run(_run(tmp_path), _links()))
    client = _client(tmp_path, picker)
    files = [("files", ("demo.wav", b"voice")), ("files", ("demo.txt", b"words"))]
    monkeypatch.setattr(uploads, "MAX_UPLOAD_BYTES", 9)
    assert client.post("/api/runs", files=files).status_code == 400
    monkeypatch.setattr(uploads, "MAX_UPLOAD_BYTES", 10)
    monkeypatch.setattr(uploads, "_MAX_FORM_BYTES", 100)
    assert client.post("/api/runs", files=files).status_code == 400
    assert not picker.files
    monkeypatch.setattr(uploads, "_MAX_FORM_BYTES", 1024)
    assert client.post("/api/runs", files=files).status_code == 200
    assert picker.files == ["demo.wav", "demo.txt"]


def test_upload_rejects_normalized_sidecar_collisions(tmp_path):
    picker = _Picker(present_run(_run(tmp_path), _links()))
    client = _client(tmp_path, picker)
    response = client.post(
        "/api/runs",
        files=[
            ("files", ("café.wav", b"voice")),
            ("files", ("café.txt", b"one")),
            ("files", ("Cafe\u0301.TXT", b"two")),
        ],
    )
    assert response.status_code == 400
    assert "More than one uploaded file" in response.json()["error"]
    assert not picker.files


def test_health_stays_available_while_reading_the_run_library(tmp_path, monkeypatch):
    picker = _Picker(present_run(_run(tmp_path), _links()))
    started, release = Event(), Event()

    def blocking_scan(_store):
        started.set()
        assert release.wait(timeout=10)
        return []

    monkeypatch.setattr(StaticDemoStore, "list_summaries", blocking_scan)
    with _client(tmp_path, picker) as client, ThreadPoolExecutor(max_workers=2) as requests:
        listing = requests.submit(client.get, "/api/runs")
        try:
            assert started.wait(timeout=3)
            assert requests.submit(client.get, "/api/health").result(timeout=3).status_code == 200
            assert not listing.done()
        finally:
            release.set()
        assert listing.result(timeout=3).json() == []


def test_health_stays_available_while_a_benchmark_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = present_run(_run(tmp_path), _links())
    picker = _Picker(document)
    started, release = Event(), Event()

    def blocking_preset(name: str, krisp: KrispSelection) -> RunDocument:
        started.set()
        assert release.wait(timeout=10)
        return document

    monkeypatch.setattr(picker, "run_preset", blocking_preset)
    with _client(tmp_path, picker) as client, ThreadPoolExecutor(max_workers=2) as requests:
        benchmark = requests.submit(client.post, "/api/presets/mixed")
        try:
            assert started.wait(timeout=3)
            health = requests.submit(client.get, "/api/health").result(timeout=3)
            assert health.json() == {"ok": True, "mode": "live"}
            assert not benchmark.done()
        finally:
            release.set()
        assert benchmark.result(timeout=3).status_code == 200


def test_unexpected_failure_has_a_readable_json_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    picker = _Picker(present_run(_run(tmp_path), _links()))

    def broken_preset(name: str, krisp: KrispSelection) -> RunDocument:
        raise RuntimeError("internal failure detail")

    monkeypatch.setattr(picker, "run_preset", broken_preset)
    client = _client(tmp_path, picker, raise_server_exceptions=False)
    response = client.post("/api/presets/mixed")
    assert response.status_code == 500
    assert "Check its logs, then try again." in response.json()["error"]
    assert "internal failure detail" not in response.text


def test_krisp_catalog_checks_configuration_without_exposing_the_key() -> None:
    cfg = load_config(ROOT / "configs" / "default.yaml")
    key_name = cfg.picker.krisp_api.api_key_env
    env = {key_name: "test-key-never-exposed"}
    catalog = catalog_from_config(cfg, env)
    assert catalog.krisp.status == "ready"
    assert catalog.krisp.model == cfg.picker.krisp_api.model
    assert "test-key-never-exposed" not in catalog.model_dump_json()
    assert catalog_from_config(cfg, {}).krisp.status == "key_required"
    assert catalog_from_config(cfg, {**env, "VIBENCH_KRISP_OFFLINE": "1"}).krisp.status == "offline"
    assert catalog_from_config(cfg, {"VIBENCH_KRISP_OFFLINE": "1"}).krisp.status == "offline"
    cfg.picker.options.remove("krisp")
    assert catalog_from_config(cfg, env).krisp.status == "disabled"
    assert catalog_from_config(cfg, {"VIBENCH_KRISP_OFFLINE": "1"}).krisp.status == "disabled"


def test_krisp_modes_are_validated_and_passed_to_the_picker(tmp_path: Path) -> None:
    picker = _Picker(present_run(_run(tmp_path), _links()))
    client = _client(tmp_path, picker, krisp_status="offline")
    files = {"files": ("call.wav", b"sample audio", "audio/wav")}
    missing = client.post("/api/runs", data={"krisp": "live"}, files=files)
    assert missing.status_code == 400
    assert "Live Krisp is unavailable" in missing.json()["error"]
    assert client.post("/api/presets/mixed?krisp=live").status_code == 400
    assert client.post("/api/presets/mixed?krisp=unknown").status_code == 400
    assert picker.selections == []
    assert client.post("/api/runs", data={"krisp": "off"}, files=files).status_code == 200
    assert client.post("/api/presets/mixed?krisp=off").status_code == 200
    ready = _client(tmp_path, picker, krisp_status="ready")
    assert ready.post("/api/runs", data={"krisp": "live"}, files=files).status_code == 200
    assert picker.selections == ["off", "off", "live"]
    assert ready.post("/api/presets/mixed?krisp=published").status_code == 400
    assert ready.post("/api/runs", data={"krisp": "cached"}, files=files).status_code == 400
    assert client.post("/api/presets/mixed?krisp=cached").status_code == 200
    published = _client(tmp_path, picker, krisp_status="key_required")
    assert published.post("/api/runs", data={"krisp": "published"}, files=files).status_code == 200
    assert picker.selections == ["off", "off", "live", "auto", "auto"]


@pytest.mark.parametrize(
    ("label", "files_ok", "mode", "measured"),
    [
        ("Krisp API (VIVA-tel)", "2", "api", True),
        ("Krisp API (VIVA-tel)", "0", "api", False),
        ("Krisp API cache (VIVA-tel)", "1", "cache_only", True),
        ("Krisp VI 2.5 (published output)", "0", "published", False),
    ],
)
def test_krisp_result_describes_the_saved_run(
    tmp_path: Path, label: str, files_ok: str, mode: str, measured: bool
) -> None:
    run = _run(tmp_path)
    row = {"option": "krisp", "label": label, "placement": "split", "files_ok": files_ok}
    run_with_krisp = replace(run, summary=[*run.summary, row])
    document = present_run(run_with_krisp, _links())
    assert document.krisp is not None
    assert (document.krisp.mode, document.krisp.measured) == (mode, measured)


def test_web_package_does_not_reference_the_krisp_client() -> None:
    text = "\n".join(
        path.read_text(encoding="utf-8") for path in (ROOT / "src/vibench/app/web").glob("*.py")
    )
    assert "enhancers.krisp_api" not in text
    assert "KRISP_API_KEY" not in text
    assert "streaming.krisp.ai" not in text


def test_benchmark_starts_refuse_a_cross_site_browser_request(tmp_path: Path) -> None:
    """A page on another site must not start a run, which could spend live Krisp time."""
    picker = _Picker(present_run(_run(tmp_path), _links()))
    client = _client(tmp_path, picker, krisp_status="ready")
    files = {"files": ("call.wav", b"sample audio", "audio/wav")}
    evil = {"origin": "https://example.invalid"}
    upload = client.post("/api/runs", data={"krisp": "live"}, files=files, headers=evil)
    assert upload.status_code == 403
    assert "local workspace" in upload.json()["error"]
    assert client.post("/api/presets/mixed?krisp=live", headers=evil).status_code == 403
    assert picker.presets == []
    assert picker.selections == []
    same = {"origin": "http://testserver"}
    assert client.post("/api/presets/mixed?krisp=off", headers=same).status_code == 200
    assert client.post("/api/presets/mixed?krisp=off").status_code == 200
    assert picker.selections == ["off", "off"]
