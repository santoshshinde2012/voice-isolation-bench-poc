"""The placement registry is the single source of truth for where the isolator sits."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vibench import placement
from vibench.config import BenchConfig, OrderTestConfig
from vibench.picker.models import PLACEMENT_LABELS
from vibench.picker_config import PickerConfig
from vibench.placement import Placement, Stream


def test_isolating_placements_are_in_order() -> None:
    assert placement.isolating() == ("isolate_then_vad", "vad_then_isolate", "split")


@pytest.mark.parametrize(
    ("name", "vad", "stt"),
    [
        ("none", "raw", "raw"),
        ("isolate_then_vad", "iso", "iso"),
        ("vad_then_isolate", "raw", "iso"),
        ("split", "iso", "raw"),
    ],
)
def test_each_placement_routes_streams(name: str, vad: str, stt: str) -> None:
    p = placement.get(name)
    assert p.vad_source("raw", "iso") == vad
    assert p.stt_source("raw", "iso") == stt
    assert p.isolates == (name != "none")


def test_split_is_vad_isolated_stt_raw() -> None:
    split = placement.get(placement.SPLIT)
    assert (split.vad_hears, split.stt_hears) == (Stream.ISOLATED, Stream.RAW)
    assert "split path" in PLACEMENT_LABELS["split"]


def test_unknown_and_duplicate_placements_fail_clearly() -> None:
    with pytest.raises(KeyError, match="Known: none"):
        placement.get("sideways")
    with pytest.raises(ValueError, match="already registered"):
        placement.register(placement.get("split"))


def test_registering_a_placement_needs_no_core_edits() -> None:
    p = Placement("raw_only_test", "x", "x", "x", Stream.RAW, Stream.RAW, "x")
    placement.register(p)
    try:
        assert placement.get("raw_only_test") is p
        assert "raw_only_test" not in placement.isolating()  # it does not isolate
    finally:
        placement._REGISTRY.pop("raw_only_test")


def test_configs_validate_placements() -> None:
    assert BenchConfig().order_test.placements == list(placement.isolating())
    with pytest.raises(ValidationError):
        OrderTestConfig(placements=["sideways"])
    with pytest.raises(ValidationError):
        PickerConfig(placements=["none"])
