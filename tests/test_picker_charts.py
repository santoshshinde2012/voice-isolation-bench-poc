import itertools
from pathlib import Path

from vibench.picker.charts import LABEL_STEP_PT, label_offsets, tradeoff_chart
from vibench.picker.models import ConfigSummary, RankedConfig


def test_far_points_keep_the_default_offset() -> None:
    assert label_offsets([(0, 0), (200, 0), (0, 100)]) == [(6.0, 4.0)] * 3


def test_coinciding_points_get_distinct_stacked_offsets() -> None:
    offs = label_offsets([(50, 50)] * 5)
    ys = [y for _, y in offs]
    assert len(set(ys)) == 5
    for a, b in itertools.combinations(ys, 2):
        assert abs(a - b) >= LABEL_STEP_PT - 1e-9
    assert offs == label_offsets([(50, 50)] * 5)  # deterministic


def test_near_but_not_identical_points_also_move() -> None:
    offs = label_offsets([(100, 100), (130, 104)])
    assert offs[0] != offs[1]


def _ranked(option: str, placement: str, rank: int | None) -> RankedConfig:
    s = ConfigSummary(
        option=option,
        label=option.upper(),
        placement=placement,
        files_ok=1,
        files_total=1,
        wer_pct=10.0,
        bystander_per_min=5.0,
        false_triggers_per_min=1.0,
        false_barge_ins_per_min=1.0,
        miss_pct=1.0,
        turn_delay_ms=300.0,
        rtf=0.01,
        latency_ms=20.0,
    )
    return RankedConfig(s, rank, 0.5 if rank else None)


def test_chart_renders_with_coinciding_points(tmp_path: Path) -> None:
    rows = [
        _ranked("raw", "none", 2),
        _ranked("dfn", "split", 1),
        _ranked("dfn", "isolate_then_vad", 3),
        _ranked("dfn", "vad_then_isolate", 4),
    ]
    out = tradeoff_chart(rows, 100.0, tmp_path / "t.png")
    assert out is not None and out.stat().st_size > 1000
