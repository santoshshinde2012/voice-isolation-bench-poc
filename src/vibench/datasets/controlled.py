"""Controlled set: LibriSpeech test-clean speech mixed with MUSAN noise or a second speaker."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from vibench.audio import FloatArray, Segment, load_audio, save_audio
from vibench.config import ControlledConfig, DownloadConfig
from vibench.datasets.base import DATASETS, Utterance
from vibench.download import download_file, get_json
from vibench.mixing import loop_to_length, mix_at_ratio, peak_normalize

log = logging.getLogger(__name__)
_PAGE = 100
_MIN_WORDS = 12
_MAX_WORDS = 32


@dataclass(frozen=True)
class SourceUtterance:
    key: str
    speaker: str
    text: str
    path: Path


class ControlledDataset:
    name = "controlled"

    def __init__(
        self,
        cfg: ControlledConfig,
        download: DownloadConfig,
        data_dir: Path,
        sample_rate: int,
        seed: int,
    ) -> None:
        self._cfg = cfg
        self._dl = download
        self._root = data_dir / "controlled"
        self._sr = sample_rate
        self._seed = seed

    # ---- sources -------------------------------------------------------------------------
    def _fetch_librispeech(self) -> list[SourceUtterance]:
        """Fetch a small, deterministic slice of test-clean (one utterance per speaker)."""
        src_dir = self._root / "librispeech"
        index_path = src_dir / "index.json"
        if index_path.exists():
            rows = json.loads(index_path.read_text())
            return [
                SourceUtterance(r["key"], r["speaker"], r["text"], Path(r["path"])) for r in rows
            ]
        chosen: dict[str, dict[str, Any]] = {}
        offset = 0
        total = 1
        while offset < total:
            page = get_json(
                self._cfg.librispeech_rows_url,
                {
                    "dataset": self._cfg.librispeech_dataset,
                    "config": "clean",
                    "split": "test",
                    "offset": offset,
                    "length": _PAGE,
                },
                self._dl,
            )
            if not isinstance(page, dict):
                raise TypeError("unexpected response from the rows API")
            total = int(page.get("num_rows_total", 0))
            for entry in page.get("rows", []):
                row = entry["row"]
                speaker = str(row["speaker_id"])
                words = len(str(row["text"]).split())
                # word count is a cheap proxy for a 4-12 s utterance
                if speaker not in chosen and _MIN_WORDS <= words <= _MAX_WORDS:
                    chosen[speaker] = row
            offset += _PAGE
        rng = np.random.default_rng(self._seed)
        speakers = sorted(chosen)
        rng.shuffle(speakers)
        out: list[SourceUtterance] = []
        for speaker in speakers:
            row = chosen[speaker]
            dest = src_dir / f"{row['id']}.wav"
            if not dest.exists():
                url = row["audio"][0]["src"]
                tmp = download_file(url, src_dir / f"{row['id']}.src", self._dl)
                samples = load_audio(tmp, self._sr)
                tmp.unlink()
                save_audio(dest, samples, self._sr)
            dur = len(load_audio(dest, self._sr)) / self._sr
            if self._cfg.min_seconds <= dur <= self._cfg.max_seconds:
                out.append(SourceUtterance(row["id"], speaker, row["text"], dest))
        index_path.write_text(
            json.dumps(
                [
                    {"key": u.key, "speaker": u.speaker, "text": u.text, "path": str(u.path)}
                    for u in out
                ],
                indent=1,
            )
        )
        return out

    def _fetch_noise(self) -> dict[str, FloatArray]:
        noise_dir = self._root / "noise"
        noises: dict[str, FloatArray] = {}
        for source in self._cfg.noise_sources:
            wav = noise_dir / f"{source.name}.wav"
            if not wav.exists():
                tmp = download_file(source.url, noise_dir / f"{source.name}.src", self._dl)
                save_audio(wav, load_audio(tmp, self._sr), self._sr)
                tmp.unlink()
            noises[source.name] = load_audio(wav, self._sr)
        return noises

    # ---- build ---------------------------------------------------------------------------
    def prepare(self) -> None:
        manifest = self._root / "manifest.json"
        if manifest.exists():
            return
        sources = self._fetch_librispeech()
        noises = self._fetch_noise()
        rng = np.random.default_rng(self._seed)
        targets = sources[: self._cfg.n_utterances]
        if len(targets) < self._cfg.n_utterances:
            log.warning("fewer utterances than requested", extra={"got": len(targets)})
        interferers = [s for s in sources if s not in targets]
        entries: list[dict[str, Any]] = []
        mix_dir = self._root / "mixes"
        for i, tgt in enumerate(targets):
            clean = load_audio(tgt.path, self._sr)
            n = len(clean)
            clean_path = mix_dir / f"{tgt.key}__clean.wav"
            clean_norm, gain = peak_normalize(clean, 0.5)
            save_audio(clean_path, clean_norm, self._sr)
            conditions: list[tuple[str, FloatArray]] = []
            for snr in self._cfg.noise_snrs_db:
                name = self._cfg.noise_sources[i % len(self._cfg.noise_sources)].name
                noise = noises[name]
                off = int(rng.integers(0, max(1, len(noise) - n)))
                conditions.append(
                    (
                        f"noise_{name}_snr{snr:g}",
                        mix_at_ratio(clean, loop_to_length(noise, n, off), snr),
                    )
                )
            other_pool = [s for s in interferers if s.speaker != tgt.speaker] or interferers
            for sir in self._cfg.interferer_sirs_db:
                other = other_pool[int(rng.integers(0, len(other_pool)))]
                bystander = loop_to_length(load_audio(other.path, self._sr), n)
                conditions.append((f"voice_sir{sir:g}", mix_at_ratio(clean, bystander, sir)))
            for cond, noisy in conditions:
                path = mix_dir / f"{tgt.key}__{cond}.wav"
                # same gain as the clean reference keeps SI-SDR/STOI comparable
                save_audio(path, (noisy * gain).astype(np.float32), self._sr)
                entries.append(
                    {
                        "key": f"{tgt.key}__{cond}",
                        "condition": cond,
                        "audio": str(path),
                        "clean": str(clean_path),
                        "text": tgt.text,
                        "duration": n / self._sr,
                    }
                )
        manifest.write_text(json.dumps({"seed": self._seed, "items": entries}, indent=1))
        log.info("controlled set built", extra={"items": len(entries)})

    def items(self) -> Iterator[Utterance]:
        data = json.loads((self._root / "manifest.json").read_text())
        for e in data["items"]:
            dur = float(e["duration"])
            yield Utterance(
                key=e["key"],
                dataset=self.name,
                condition=e["condition"],
                audio_path=Path(e["audio"]),
                reference_text=e["text"],
                segments=(Segment(0.0, dur, "primary"),),
                clean_path=Path(e["clean"]),
            )


@DATASETS.register("controlled")
def _factory(**kwargs: Any) -> ControlledDataset:
    return ControlledDataset(**kwargs)
