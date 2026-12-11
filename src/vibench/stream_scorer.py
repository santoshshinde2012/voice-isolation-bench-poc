"""Score one audio stream of a labelled recording: WER, turn-taking and bystander words.

Shared by the enterprise checks (narrowband, resilience drill) so every arm is measured the
same way as the streaming check and placement test."""

from __future__ import annotations

from dataclasses import dataclass

from vibench.agent.simulator import simulate
from vibench.agent.vad import FrameVAD, probs_to_regions
from vibench.audio import FloatArray
from vibench.config import BargeInConfig, VADConfig
from vibench.datasets.base import Utterance
from vibench.metrics.bystander import count_words_in_spans, non_target_spans
from vibench.metrics.text import TextNormalizer
from vibench.metrics.wer import word_error_counts
from vibench.pipeline import turn_columns
from vibench.transcribe.base import Transcriber


@dataclass(frozen=True)
class StreamScorer:
    transcriber: Transcriber
    vad: FrameVAD
    vad_cfg: VADConfig
    barge_in: BargeInConfig
    normalizer: TextNormalizer
    sample_rate: int = 16000

    def score(self, utt: Utterance, samples: FloatArray) -> dict[str, object]:
        tr = self.transcriber.transcribe(samples, self.sample_rate)
        probs = self.vad.probabilities(samples, self.sample_rate)
        regions = probs_to_regions(probs, self.vad.frame_s, self.vad_cfg)
        tm = simulate(regions, utt.segments, self.barge_in)
        spans = non_target_spans(utt.segments, self.barge_in.boundary_tolerance_s)
        return {
            **turn_columns(tm),
            "bystander_words": count_words_in_spans(tr.words, spans),
            **word_error_counts(utt.reference_text, tr.text, self.normalizer),
        }
