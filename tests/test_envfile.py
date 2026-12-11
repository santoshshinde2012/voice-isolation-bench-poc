from pathlib import Path

import pytest

from vibench.envfile import load_default_env, load_env_file, parse_env


def test_parse_handles_export_quotes_comments_and_blanks() -> None:
    text = """
# a comment
PLAIN=abc
export EXPORTED=def
DQ="with spaces # kept"
SQ='single'
TRAIL=value # comment
EMPTY=
  SPACED  =  padded
1BAD=x
NOEQUALS
=nokey
"""
    assert parse_env(text) == {
        "PLAIN": "abc",
        "EXPORTED": "def",
        "DQ": "with spaces # kept",
        "SQ": "single",
        "TRAIL": "value",
        "EMPTY": "",
        "SPACED": "padded",
    }


def test_value_may_contain_equals() -> None:
    assert parse_env("TOKEN=a=b==") == {"TOKEN": "a=b=="}


def test_shell_env_wins_but_empty_is_filled(tmp_path: Path) -> None:
    f = tmp_path / ".env"
    f.write_text("A=file\nB=file\nC=file\n")
    env = {"A": "shell", "B": ""}
    loaded = load_env_file(f, env)
    assert env == {"A": "shell", "B": "file", "C": "file"}
    assert sorted(loaded) == ["B", "C"]


def test_missing_file_is_fine(tmp_path: Path) -> None:
    env: dict[str, str] = {}
    assert load_env_file(tmp_path / "nope", env) == [] and env == {}


def test_load_default_prefers_cwd_and_does_not_log_values(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / ".env").write_text("SECRET_TOKEN=supersecretvalue\n")
    env: dict[str, str] = {}
    with caplog.at_level("INFO"):
        names = load_default_env(tmp_path, env, project_root=tmp_path)
    assert "SECRET_TOKEN" in names and env["SECRET_TOKEN"] == "supersecretvalue"
    logged = " ".join(f"{r.getMessage()} {vars(r)}" for r in caplog.records)
    assert "supersecretvalue" not in logged and "SECRET_TOKEN" in logged


def test_cli_main_loads_env_without_overriding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    from vibench import cli

    (tmp_path / ".env").write_text("VIBENCH_TEST_A=file\nVIBENCH_TEST_B=file\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VIBENCH_TEST_A", "shell")
    monkeypatch.delenv("VIBENCH_TEST_B", raising=False)
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text("{}\n")
    try:
        cli.main(["info", "--config", str(cfg)])
        assert os.environ["VIBENCH_TEST_A"] == "shell"
        assert os.environ["VIBENCH_TEST_B"] == "file"
    finally:
        os.environ.pop("VIBENCH_TEST_B", None)
