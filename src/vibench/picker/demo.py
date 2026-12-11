"""Builds the one-click demo folders from data that ``vibench prepare`` already downloaded.

* mixed: three controlled LibriSpeech mixes plus three Krisp benchmark recordings.
* krisp: the three Krisp recordings only (Krisp's published outputs cover these).
* conversation: short synthetic calls made from LibriSpeech: two long turns, three one-word
  turns, a bystander-only stretch and noise-only gaps, all labelled. One-word turns are cut
  from clean LibriSpeech speech with Whisper word timestamps, so their edges are approximate.

Everything is written under ``data/`` (git-ignored). Krisp audio is CC BY-NC 4.0 and is only
copied locally, never redistributed.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from vibench.audio import FloatArray, Segment, load_audio, save_audio
from vibench.config import BenchConfig
from vibench.datasets.user_folder import AUDIO_SUFFIXES, InputError
from vibench.mixing import loop_to_length, rms
from vibench.picker_config import DemoPreset
from vibench.transcribe.base import Transcriber

log = logging.getLogger(__name__)

MISSING_DATA = (
    "demo data is missing: run `vibench prepare` once (it downloads LibriSpeech test-clean, "
    "the noise clips and the Krisp benchmark set into data/)"
)
SPEECH_RMS = 0.05


@dataclass(frozen=True)
class Source:
    path: Path
    text: str
    speaker: str


def _has_audio(folder: Path) -> bool:
    return folder.is_dir() and any(p.suffix.lower() in AUDIO_SUFFIXES for p in folder.iterdir())


def _write_segments(path: Path, segments: Sequence[Segment]) -> None:
    data = [
        {"start": round(s.start, 3), "end": round(s.end, 3), "label": s.label} for s in segments
    ]
    path.write_text(json.dumps(data), encoding="utf-8")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


class DemoBuilder:
    def __init__(
        self,
        cfg: BenchConfig,
        transcriber: Callable[[], Transcriber],
        sample_rate: int = 16000,
    ) -> None:
        self.cfg = cfg
        self._transcriber = transcriber
        self.sr = sample_rate

    # ---------------------------------------------------------------- sources --
    @property
    def _controlled(self) -> Path:
        return self.cfg.paths.data_dir / "controlled"

    @property
    def _krisp_root(self) -> Path:
        return self.cfg.paths.data_dir / "krisp" / self.cfg.krisp.repo_id.split("/")[-1]

    def _manifest(self) -> list[dict[str, object]]:
        path = self._controlled / "manifest.json"
        if not path.exists():
            raise InputError(MISSING_DATA)
        items = json.loads(path.read_text(encoding="utf-8"))["items"]
        return list(items)

    def _sources(self) -> list[Source]:
        seen: dict[str, Source] = {}
        for item in self._manifest():
            clean = Path(str(item["clean"]))
            key = clean.name.split("__")[0]
            if key not in seen and clean.exists():
                seen[key] = Source(clean, str(item["text"]), key.split("-")[0])
        if len(seen) < 4:
            raise InputError(MISSING_DATA)
        return [seen[k] for k in sorted(seen)]

    # ------------------------------------------------------------------ kinds --
    def ensure(self, preset: DemoPreset) -> Path:
        folder = preset.folder
        if _has_audio(folder):
            return folder
        folder.mkdir(parents=True, exist_ok=True)
        if preset.kind in ("mixed", "krisp"):
            if preset.kind == "mixed":
                self._copy_mixes(folder)
            self._copy_krisp(folder)
        else:
            self._build_conversations(folder)
        log.info("demo folder built", extra={"folder": str(folder), "kind": preset.kind})
        return folder

    def _copy_mixes(self, folder: Path) -> None:
        by_key = {str(i["key"]): i for i in self._manifest()}
        for key in self.cfg.picker.demo_data.mixes:
            item = by_key.get(key)
            if item is None or not Path(str(item["audio"])).exists():
                raise InputError(f"{MISSING_DATA} (missing mix {key})")
            stem = "mix_" + key.replace("__", "_")
            shutil.copy2(Path(str(item["audio"])), folder / f"{stem}.wav")
            (folder / f"{stem}.txt").write_text(str(item["text"]), encoding="utf-8")
            label = "mix" if "voice" in key else "primary"
            _write_segments(
                folder / f"{stem}.segments.json",
                [Segment(0.0, float(str(item["duration"])), label)],
            )

    def _copy_krisp(self, folder: Path) -> None:
        for rel in self.cfg.picker.demo_data.krisp_files:
            src = self._krisp_root / rel
            if not src.exists():
                raise InputError(f"{MISSING_DATA} (missing Krisp file {rel})")
            scene, name = rel.split("/")
            shutil.copy2(src, folder / f"krisp_{scene}_{Path(name).stem}.wav")

    # ----------------------------------------------------------- conversation --
    def _cut_word(self, src: Source, used: set[str]) -> tuple[FloatArray, str] | None:
        audio = load_audio(src.path, self.sr)
        ref = set(_words(src.text))
        for w in self._transcriber().transcribe(audio, self.sr).words:
            tokens = _words(w.text)
            if len(tokens) != 1:
                continue
            token = tokens[0]
            dur = w.end - w.start
            if len(token) < 3 or token not in ref or token in used or not 0.25 <= dur <= 0.8:
                continue
            a = max(0, int((w.start - 0.04) * self.sr))
            b = min(len(audio), int((w.end + 0.06) * self.sr))
            used.add(token)
            return audio[a:b], token
        return None

    def _level(self, x: FloatArray, target_rms: float) -> FloatArray:
        r = rms(x)
        return (x * (target_rms / r)).astype(np.float32) if r > 0 else x

    def _build_conversations(self, folder: Path) -> None:
        dd = self.cfg.picker.demo_data
        sources = self._sources()
        rng = np.random.default_rng(dd.seed)
        noise_dir = self._controlled / "noise"
        noises = sorted(noise_dir.glob("*.wav"))
        if not noises:
            raise InputError(MISSING_DATA)
        used: set[str] = set()
        for i in range(dd.conversations):
            a, b = sources[(4 * i) % len(sources)], sources[(4 * i + 1) % len(sources)]
            others = [s for s in sources if s.speaker not in (a.speaker, b.speaker)] or sources
            bystander = others[int(rng.integers(0, len(others)))]
            words: list[tuple[FloatArray, str]] = []
            for k in range(len(sources)):
                if len(words) == 3:
                    break
                cand = sources[(4 * i + 2 + k) % len(sources)]
                cut = self._cut_word(cand, used)
                if cut is not None:
                    words.append(cut)
            if len(words) < 3:
                raise InputError("could not cut enough one-word turns for the demo")
            bys = load_audio(bystander.path, self.sr)[: int(2.5 * self.sr)]
            plan: list[tuple[str, FloatArray | float, str]] = [
                ("noise", 1.0, ""),
                ("primary", load_audio(a.path, self.sr), a.text),
                ("noise", 1.2, ""),
                ("primary", words[0][0], words[0][1]),
                ("noise", 1.0, ""),
                ("secondary", bys, ""),
                ("noise", 1.0, ""),
                ("primary", words[1][0], words[1][1]),
                ("noise", 0.9, ""),
                ("primary", words[2][0], words[2][1]),
                ("noise", 1.2, ""),
                ("primary", load_audio(b.path, self.sr), b.text),
                ("noise", 1.5, ""),
            ]
            pieces: list[FloatArray] = []
            segments: list[Segment] = []
            texts: list[str] = []
            t = 0.0
            for label, content, text in plan:
                if isinstance(content, float):
                    piece = np.zeros(int(content * self.sr), dtype=np.float32)
                elif label == "secondary":
                    piece = self._level(content, SPEECH_RMS / 10 ** (dd.bystander_sir_db / 20))
                else:
                    piece = self._level(content, SPEECH_RMS)
                dur = len(piece) / self.sr
                segments.append(Segment(t, t + dur, label))
                if text:
                    texts.append(text)
                pieces.append(piece)
                t += dur
            speech = np.concatenate(pieces)
            noise_src = load_audio(noises[i % len(noises)], self.sr)
            off = int(rng.integers(0, max(1, len(noise_src) - len(speech))))
            noise = self._level(
                loop_to_length(noise_src, len(speech), off),
                SPEECH_RMS / 10 ** (dd.conversation_snr_db / 20),
            )
            mix = np.clip(speech + noise, -1.0, 1.0).astype(np.float32)
            stem = f"conversation_{i + 1:02d}"
            save_audio(folder / f"{stem}.wav", mix, self.sr)
            (folder / f"{stem}.txt").write_text(" ".join(texts).lower(), encoding="utf-8")
            _write_segments(folder / f"{stem}.segments.json", segments)
