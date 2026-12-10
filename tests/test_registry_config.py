from __future__ import annotations

from pathlib import Path

import pytest

from vibench.audio import AudioClip
from vibench.config import BenchConfig, load_config
from vibench.datasets.krisp import parse_segments, select_rows
from vibench.enhancers.base import Enhancer, EnhancerUnavailableError
from vibench.enhancers.krisp_reference import KrispReferenceEnhancer
from vibench.enhancers.raw import RawEnhancer
from vibench.registry import Registry
from vibench.results import CsvSink


def test_registry_create_and_unknown():
    reg: Registry[int] = Registry("thing")
    reg.register("one")(lambda: 1)
    assert reg.create("one") == 1 and "one" in reg
    with pytest.raises(KeyError):
        reg.create("two")
    with pytest.raises(ValueError):
        reg.register("one")(lambda: 1)


def test_default_config_loads():
    cfg = load_config(Path(__file__).parents[1] / "configs" / "default.yaml")
    assert cfg.sample_rate == 16000
    assert "raw" in cfg.enhancers


def test_config_rejects_other_sample_rates():
    with pytest.raises(ValueError):
        BenchConfig(sample_rate=8000)


def test_raw_enhancer_is_identity(tone):
    clip = AudioClip("k", tone, 16000)
    assert isinstance(RawEnhancer(), Enhancer)
    assert RawEnhancer().enhance(clip) is clip


def test_krisp_reference_unavailable_for_other_clips(tone):
    with pytest.raises(EnhancerUnavailableError):
        KrispReferenceEnhancer().enhance(AudioClip("k", tone, 16000))


def test_parse_segments_sorted_and_none_safe():
    segs = parse_segments(
        [
            {"start": 5, "end": 6, "label": "noise"},
            {"start": 0, "end": 5, "label": "mix", "text": "hi"},
        ]
    )
    assert [s.label for s in segs] == ["mix", "noise"] and segs[0].has_target
    assert parse_segments(None) == ()


def test_select_rows_deterministic():
    rows = [{"id": "003"}, {"id": "001"}, {"id": "002"}]
    assert [r["id"] for r in select_rows(rows, 2)] == ["001", "002"]


def test_csv_sink_resumes(tmp_path):
    sink = CsvSink(tmp_path / "r.csv", ("k",))
    sink.write({"k": "a", "v": 1})
    again = CsvSink(tmp_path / "r.csv", ("k",))
    assert again.done({"k": "a"}) and not again.done({"k": "b"})
    again.write({"k": "b", "v": 2, "extra": 3})
    text = (tmp_path / "r.csv").read_text().splitlines()
    assert text[0] == "k,v,extra" and len(text) == 3
