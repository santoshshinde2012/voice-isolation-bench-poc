from vibench.live_agent import AGENT_PORTS, AGENT_SERVICE, discover_agent_modes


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
