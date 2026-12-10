from __future__ import annotations

from pathlib import Path
from typing import Any

from vibench.audio import FloatArray
from vibench.config import TranscriberConfig
from vibench.transcribe.base import TRANSCRIBERS, Transcript, Word


class FasterWhisperTranscriber:
    """faster-whisper on CPU. Word timestamps are on; temperature fallback is off for speed
    and determinism. ``condition_on_previous_text`` is off to limit runaway repetition."""

    def __init__(self, cfg: TranscriberConfig, cache_dir: Path) -> None:
        from faster_whisper import WhisperModel

        self._cfg = cfg
        self.name = f"faster_whisper:{cfg.model_size}"
        self._model = WhisperModel(
            cfg.model_size,
            device="cpu",
            compute_type=cfg.compute_type,
            cpu_threads=cfg.cpu_threads,
            download_root=str(cache_dir),
        )

    def transcribe(
        self, samples: FloatArray, sample_rate: int, *, vad_filter: bool = False
    ) -> Transcript:
        if sample_rate != 16000:
            raise ValueError("faster-whisper expects 16 kHz audio")
        segments, _info = self._model.transcribe(
            samples,
            language=self._cfg.language,
            beam_size=self._cfg.beam_size,
            vad_filter=vad_filter,
            word_timestamps=True,
            condition_on_previous_text=False,
            temperature=0.0,
        )
        words: list[Word] = []
        texts: list[str] = []
        for seg in segments:
            texts.append(seg.text.strip())
            for w in seg.words or []:
                words.append(Word(w.word.strip(), float(w.start), float(w.end)))
        return Transcript(" ".join(t for t in texts if t), tuple(words))


@TRANSCRIBERS.register("faster_whisper")
def _factory(**kwargs: Any) -> FasterWhisperTranscriber:
    return FasterWhisperTranscriber(**kwargs)
