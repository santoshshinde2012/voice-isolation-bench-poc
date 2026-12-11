"""Small deterministic fakes for picker engine tests (no models, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import numpy.typing as npt

from vibench.audio import AudioClip, FloatArray, save_audio
from vibench.config import BargeInConfig, VADConfig
from vibench.metrics.bystander import BystanderWordsMetric
from vibench.metrics.wer import WerMetric
from vibench.picker.engine import PickerComponents, PickerEngine
from vibench.picker.models import OptionSpec
from vibench.picker.telephony import G711Telephony
from vibench.picker_config import PickerConfig
from vibench.transcribe.base import Transcript, Word

SR = 16000
WORD_S = 0.25


def _rms_frames(x: FloatArray, hop: int) -> npt.NDArray[np.float64]:
    n = len(x) // hop
    f = x[: n * hop].reshape(n, hop).astype(np.float64)
    return np.sqrt(np.mean(f * f, axis=1))


class EnergyVAD:
    name = "energy"
    frame_s = 512 / SR

    def probabilities(self, samples: FloatArray, sample_rate: int) -> npt.NDArray[np.float64]:
        return np.clip(_rms_frames(samples, 512) * 8.0, 0.0, 1.0)


class EnergyTranscriber:
    """Writes one word per loud 250 ms window: 'hello' when loud, 'tv' when quieter."""

    name = "energy"

    def __init__(self) -> None:
        self.calls = 0

    def transcribe(
        self, samples: FloatArray, sample_rate: int, *, vad_filter: bool = False
    ) -> Transcript:
        self.calls += 1
        hop = int(WORD_S * sample_rate)
        words = []
        for i, r in enumerate(_rms_frames(samples, hop)):
            if r > 0.06:
                text = "hello"
            elif r > 0.012:
                text = "tv"
            elif not vad_filter and r == 0.0:
                text = "thanks"  # a silence 'hallucination' on near-silent audio
            else:
                continue
            words.append(Word(text, i * WORD_S, (i + 1) * WORD_S))
        return Transcript(" ".join(w.text for w in words), tuple(words))


class Passthrough:
    name = "raw"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        return clip


class Halver:
    name = "half"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        return clip.with_samples((clip.samples * 0.5).astype(np.float32))


class Gate:
    """Zeroes every 20 ms frame below a level: a suppressor that outputs digital silence."""

    name = "gate"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        x = clip.samples.copy()
        hop = int(0.02 * clip.sample_rate)
        for i in range(0, len(x), hop):
            if float(np.sqrt(np.mean(x[i : i + hop] ** 2))) < 0.05:
                x[i : i + hop] = 0.0
        return clip.with_samples(x)


SEGMENTS = [
    {"start": 0.0, "end": 1.0, "label": "noise"},
    {"start": 1.0, "end": 3.0, "label": "primary"},
    {"start": 3.0, "end": 4.0, "label": "noise"},
    {"start": 4.0, "end": 4.6, "label": "primary"},
    {"start": 4.6, "end": 5.5, "label": "noise"},
    {"start": 5.5, "end": 7.5, "label": "secondary"},
    {"start": 7.5, "end": 9.0, "label": "noise"},
]


def conversation(seed: int) -> FloatArray:
    rng = np.random.default_rng(seed)
    n = int(9.0 * SR)
    x = rng.normal(0, 0.003, n).astype(np.float32)
    t = np.arange(n) / SR
    for seg in SEGMENTS:
        a, b = int(seg["start"] * SR), int(seg["end"] * SR)
        if seg["label"] == "primary":
            x[a:b] += 0.2 * np.sin(2 * np.pi * 300 * t[a:b]).astype(np.float32)
        elif seg["label"] == "secondary":
            x[a:b] += 0.04 * np.sin(2 * np.pi * 700 * t[a:b]).astype(np.float32)
    return x


def write_folder(folder: Path, n: int = 2) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        stem = f"call_{i}"
        save_audio(folder / f"{stem}.wav", conversation(i), SR)
        (folder / f"{stem}.txt").write_text("hello " * 10, encoding="utf-8")
        (folder / f"{stem}.segments.json").write_text(json.dumps(SEGMENTS), encoding="utf-8")
    return folder


def options() -> list[OptionSpec]:
    return [
        OptionSpec("raw", "Raw", Passthrough(), "raw"),
        OptionSpec("half", "Half", Halver(), "half"),
        OptionSpec("gate", "Gate", Gate(), "gate"),
        OptionSpec("krisp", "Krisp", None, "krisp_reference", unavailable_reason="needs key"),
    ]


def engine(tmp: Path) -> tuple[PickerEngine, EnergyTranscriber]:
    cfg = PickerConfig(
        output_dir=tmp / "runs",
        cache_dir=tmp / "cache",
        algorithmic_latency_ms={"raw": 0, "half": 10, "gate": 30, "krisp_reference": 15},
    )
    tr = EnergyTranscriber()
    comps = PickerComponents(
        transcriber=tr,
        vad=EnergyVAD(),
        options=options(),
        wer_metric=WerMetric(normalizer=str.lower),
        bystander_metric=BystanderWordsMetric(tolerance_s=0.3),
        vad_cfg=VADConfig(threshold=0.35),
        barge_in=BargeInConfig(),
        channel=G711Telephony(),
        normalize=str.lower,
    )
    return PickerEngine(cfg, comps), tr
