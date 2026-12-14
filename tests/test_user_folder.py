from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from vibench.datasets.krisp_index import KrispLocalIndex
from vibench.datasets.user_folder import InputError, UserFolderDataset, parse_audacity_labels
from vibench.picker.service import parse_pasted_transcripts


def _wav(path: Path, seconds: float = 0.5, seed: int = 0) -> Path:
    rng = np.random.default_rng(seed)
    sf.write(path, (0.1 * rng.standard_normal(int(16000 * seconds))).astype(np.float32), 16000)
    return path


def test_sidecars_and_pasted_transcripts(tmp_path: Path) -> None:
    _wav(tmp_path / "a.wav")
    (tmp_path / "a.txt").write_text("hello world")
    (tmp_path / "a.segments.json").write_text(
        json.dumps(
            [
                {"start": 0, "end": 0.3, "label": "primary"},
                {"start": 0.3, "end": 0.5, "label": "secondary"},
            ]
        )
    )
    _wav(tmp_path / "b.wav", seed=1)
    (tmp_path / "b.labels.txt").write_text("0.0\t0.2\tnoise\n0.2\t0.5\tprimary\n")
    _wav(tmp_path / "c.wav", seed=2)
    items = {u.key: u for u in UserFolderDataset(tmp_path, transcripts={"c.wav": "pasted"}).items()}
    assert items["a"].reference_text == "hello world"
    assert items["a"].meta["reference_source"] == "sidecar"
    assert [s.label for s in items["a"].segments] == ["primary", "secondary"]
    assert items["b"].meta["segments_source"] == "audacity_labels"
    assert items["b"].meta["reference_source"] == "none"
    assert items["c"].reference_text == "pasted" and items["c"].meta["reference_source"] == "pasted"


def test_bad_inputs_raise_clear_errors(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="not found"):
        list(UserFolderDataset(tmp_path / "missing").items())
    with pytest.raises(InputError, match="no audio files"):
        list(UserFolderDataset(tmp_path).items())
    with pytest.raises(InputError, match="unknown label"):
        parse_audacity_labels("0\t1\tdog\n")
    with pytest.raises(InputError, match=r"file\.wav: text"):
        parse_pasted_transcripts("no separator here")


@pytest.mark.parametrize(
    ("name", "data", "reason"),
    [
        ("a.segments.json", b"{}", "array"),
        ("a.segments.json", b'[{"start": 0}]', "start, end and label"),
        ("a.segments.json", b'[{"start": 0, "end": NaN, "label": "noise"}]', "finite"),
        ("a.labels.txt", b"b\t1\tprimary", "numbers"),
        ("a.labels.txt", b"0.3\t0.2\tprimary", "start < end"),
        ("a.txt", b"\xff", "UTF-8"),
    ],
)
def test_invalid_sidecars_are_input_errors(
    tmp_path: Path, name: str, data: bytes, reason: str
) -> None:
    _wav(tmp_path / "a.wav")
    (tmp_path / name).write_bytes(data)
    with pytest.raises(InputError, match=reason):
        list(UserFolderDataset(tmp_path).items())


def test_recordings_cannot_share_a_playback_id(tmp_path: Path) -> None:
    _wav(tmp_path / "Call.wav")
    _wav(tmp_path / "call.flac")
    with pytest.raises(InputError, match="unique name"):
        list(UserFolderDataset(tmp_path).items())


def test_unreadable_or_empty_recordings_are_input_errors(tmp_path: Path) -> None:
    audio = tmp_path / "broken.wav"
    audio.write_bytes(b"invalid")
    with pytest.raises(InputError, match=r"Cannot read broken\.wav"):
        list(UserFolderDataset(tmp_path).items())
    _wav(audio, seconds=0)
    with pytest.raises(InputError, match="contains no audio"):
        list(UserFolderDataset(tmp_path).items())


def test_pasted_transcript_parsing() -> None:
    assert parse_pasted_transcripts("a.wav: hi there\n\nb: ok: yes\n") == {
        "a.wav": "hi there",
        "b": "ok: yes",
    }


def test_krisp_files_are_recognized_by_content(tmp_path: Path) -> None:
    raw = tmp_path / "krisp_raw" / "phone_calls"
    raw.mkdir(parents=True)
    _wav(raw / "107.wav", seed=7)
    row = {
        "file_name": "107.wav",
        "id": "107",
        "full_transcript": "hi olivia",
        "segments": [{"start": 0.0, "end": 0.5, "label": "primary"}],
    }
    (raw / "metadata.jsonl").write_text(json.dumps(row) + "\n")
    processed = tmp_path / "krisp_processed" / "phone_calls" / "vi_2_5_default"
    processed.mkdir(parents=True)
    _wav(processed / "107.wav", seed=8)
    upload = tmp_path / "upload"
    upload.mkdir()
    (upload / "my_call.wav").write_bytes((raw / "107.wav").read_bytes())
    index = KrispLocalIndex(
        tmp_path / "krisp_raw", tmp_path / "krisp_processed", ("vi_2_5_default",)
    )
    (utt,) = UserFolderDataset(upload, index).items()
    assert utt.meta["krisp_match"] == "phone_calls/107"
    assert utt.reference_text == "hi olivia" and utt.meta["reference_source"] == "krisp_metadata"
    assert utt.meta["ref:vi_2_5_default"].endswith("vi_2_5_default/107.wav")
    assert utt.condition == "phone_calls"
