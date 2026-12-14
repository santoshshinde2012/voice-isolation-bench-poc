from unittest.mock import patch

import pytest

from vibench.live_agent import (
    AGENT_PORTS,
    AGENT_SERVICE,
    AgentUnavailableError,
    agent_ports,
    discover_agent_modes,
    signal_agent,
)


def test_discovery_requires_the_worker_and_its_configured_mode() -> None:
    responses = {
        AGENT_PORTS["raw"]: {"service": AGENT_SERVICE, "mode": "raw"},
        AGENT_PORTS["isolated"]: {"service": AGENT_SERVICE, "mode": "raw"},
        AGENT_PORTS["split"]: {"service": "another-service", "mode": "split"},
    }

    assert discover_agent_modes(responses.get) == {
        "raw": f"http://127.0.0.1:{AGENT_PORTS['raw']}/client/",
    }


def test_discovery_returns_empty_without_matching_workers() -> None:
    assert discover_agent_modes(lambda _port: None) == {}


@pytest.mark.parametrize("value", ["0", "-1", "65536", "bad", "7864"])
def test_bad_or_duplicate_ports_are_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="port"):
        agent_ports({"VIBENCH_AGENT_SPLIT_PORT": value})


def test_port_override_is_used_for_discovery_and_ice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VIBENCH_AGENT_SPLIT_PORT", "7895")
    worker = {"service": AGENT_SERVICE, "mode": "split"}
    assert discover_agent_modes({7895: worker}.get) == {"split": "http://127.0.0.1:7895/client/"}
    with (
        patch("vibench.live_agent._probe", return_value=worker) as probe,
        patch("vibench.live_agent.HTTPConnection") as http,
    ):
        reply = http.return_value.getresponse.return_value
        reply.status = 200
        reply.read.return_value = b"{}"
        assert signal_agent("split", "ice", "test", b"{}") == (200, b"{}")
        assert probe.call_args.args == (7895,)
        # A cold worker can be busy loading models while the browser sends candidates.
        assert probe.call_args.kwargs["timeout"] > 1.0
        assert http.call_args.args == ("127.0.0.1", 7895)
        assert http.return_value.request.call_args.args == ("PATCH", "/sessions/test/api/offer")


def test_a_port_override_still_requires_the_expected_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VIBENCH_AGENT_SPLIT_PORT", "7895")
    with (
        patch("vibench.live_agent._probe", return_value={"service": AGENT_SERVICE, "mode": "raw"}),
        patch("vibench.live_agent.HTTPConnection") as http,
    ):
        with pytest.raises(AgentUnavailableError):
            signal_agent("split", "offer", "test", b"{}")
        http.assert_not_called()
