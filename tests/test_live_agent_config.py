import pytest
from examples.live_agent.config import load_config


def test_live_agent_configuration_accepts_explicit_mode_and_keeps_keys_out_of_repr() -> None:
    config = load_config(
        {
            "VIBENCH_AGENT_MODE": "split",
            "OPENAI_API_KEY": "llm-test-secret",
            "OPENAI_VOICE": "cedar",
        }
    )
    assert config.mode == "split"
    assert config.openai_api_key == "llm-test-secret"
    assert config.openai_voice == "cedar"
    assert "test-secret" not in repr(config)


def test_live_agent_configuration_explains_missing_keys() -> None:
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        load_config({})
