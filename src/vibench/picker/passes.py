"""One scoring pass over recordings: enhance, gate, measure, and keep playback audio."""

from __future__ import annotations

import dataclasses
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from vibench.agent.simulator import simulate
from vibench.agent.vad import SpeechRegion, gate_audio, probs_to_regions
from vibench.audio import AudioClip, FloatArray, load_audio, save_audio
from vibench.datasets.base import Utterance
from vibench.datasets.krisp_index import file_sha256
from vibench.enhancers.base import EnhancerUnavailableError
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.metrics.base import MetricInput
from vibench.picker import diagnostics as diag
from vibench.picker.models import (
    NO_ISOLATION,
    STATUS_FAILED,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    FileMeasurement,
    InputInfo,
    OptionSpec,
)
from vibench.picker.run_types import PSEUDO, PickerComponents, Progress
from vibench.picker_config import PickerConfig
from vibench.placement import get as get_placement
from vibench.transcribe.base import Transcript, Word

log = logging.getLogger(__name__)


@dataclass
class PassResult:
    utterances: list[Utterance]
    inputs: list[InputInfo]
    rows: list[FileMeasurement]
    audio: dict[str, dict[str, FloatArray]]
    #: stream ("raw" or option name) -> file key -> VAD probabilities
    probs: dict[str, dict[str, npt.NDArray[np.float64]]]
    #: file key -> config id -> words the STT wrote (VAD-gated)
    words: dict[str, dict[str, tuple[Word, ...]]]


class FilePass:
    """Scores every option and placement on one set of recordings."""

    def __init__(
        self, cfg: PickerConfig, components: PickerComponents, cache: EnhancedAudioCache
    ) -> None:
        self.cfg = cfg
        self.c = components
        self.sr = components.sample_rate
        self.cache = cache

    # ---------------------------------------------------------------- helpers --
    def _probs(self, samples: FloatArray) -> npt.NDArray[np.float64]:
        return self.c.vad.probabilities(samples, self.sr)

    def _regions(self, probs: npt.NDArray[np.float64]) -> list[SpeechRegion]:
        return probs_to_regions(probs, self.c.vad.frame_s, self.c.vad_cfg)

    def _enhance(self, spec: OptionSpec, clip: AudioClip, digest: str) -> tuple[FloatArray, float]:
        assert spec.enhancer is not None
        return self.cache.get(spec.enhancer, clip, digest[:24])

    def _stream_checks(
        self, utt: Utterance, samples: FloatArray, probe: bool
    ) -> tuple[float, float, float]:
        """(digital silence %, hallucinated words, no-speech seconds) for one audio stream."""
        dc = self.cfg.diagnostics
        silence = diag.digital_silence_pct(samples, self.sr, dc.digital_silence_dbfs)
        tol = self.c.barge_in.boundary_tolerance_s
        no_speech = diag.no_speech_seconds(utt.segments, tol)
        if not probe or no_speech <= 0:
            return silence, math.nan, 0.0
        words = self.c.transcriber.transcribe(samples, self.sr, vad_filter=False).words
        return silence, float(diag.hallucinated_words(words, utt.segments, tol)), no_speech

    def _measure(
        self,
        utt: Utterance,
        option: str,
        placement: str,
        stt_audio: FloatArray,
        regions: Sequence[SpeechRegion],
        rtf: float,
        extra: Mapping[str, float],
    ) -> tuple[FileMeasurement, Transcript]:
        gated = gate_audio(stt_audio, self.sr, regions)
        transcript = self.c.transcriber.transcribe(gated, self.sr)
        inp = MetricInput(utt, gated, self.sr, None, transcript)
        wer = self.c.wer_metric.compute(inp) if utt.reference_text.strip() else {}
        bys = self.c.bystander_metric.compute(inp)
        errors = wer["substitutions"] + wer["deletions"] + wer["insertions"] if wer else math.nan
        base = FileMeasurement(
            file=utt.key,
            option=option,
            placement=placement,
            status=STATUS_OK,
            rtf=rtf,
            errors=errors,
            ref_words=wer.get("ref_words", math.nan) if wer else math.nan,
            bystander_words=bys.get("bystander_words", math.nan),
            bystander_seconds=bys.get("bystander_seconds", 0.0),
            onset_loss_db=extra.get("onset_loss_db", math.nan),
            digital_silence_pct=extra.get("digital_silence_pct", math.nan),
            halluc_words=extra.get("halluc_words", math.nan),
            no_speech_s=extra.get("no_speech_s", 0.0),
        )
        if not utt.segments:
            return base, transcript
        tm = simulate(regions, utt.segments, self.c.barge_in)
        short, dropped = diag.short_turn_counts(
            regions, utt.segments, self.cfg.diagnostics.short_turn_max_s
        )
        return (
            dataclasses.replace(
                base,
                false_triggers=float(tm.false_triggers),
                false_barge_ins=float(tm.false_barge_ins),
                non_target_s=tm.non_target_seconds,
                target_s=tm.target_seconds,
                missed_target_s=tm.missed_target_seconds,
                turn_start_delays=tm.turn_start_delays,
                short_turns=float(short) if short else math.nan,
                short_turns_dropped=float(dropped) if short else math.nan,
            ),
            transcript,
        )

    def _placements(self, spec: OptionSpec) -> list[str]:
        return [NO_ISOLATION] if spec.name == "raw" else list(self.cfg.placements)

    # ------------------------------------------------------------------ passes --
    def _pass(
        self,
        utterances: Sequence[Utterance],
        notify: Progress,
        span: tuple[float, float],
        options: Sequence[OptionSpec],
        *,
        probe: bool,
        stage: str,
    ) -> PassResult:
        steps = max(1, len(utterances) * len(options))
        done = 0
        res = PassResult([], [], [], {}, {"raw": {}}, {})
        onset_window = self.cfg.diagnostics.onset_window_s
        for utt in utterances:
            clip = AudioClip(utt.key, load_audio(utt.audio_path, self.sr), self.sr, dict(utt.meta))
            digest = file_sha256(utt.audio_path)
            raw_probs = self._probs(clip.samples)
            raw_regions = self._regions(raw_probs)
            res.probs["raw"][utt.key] = raw_probs
            ref_source = utt.meta.get("reference_source", "none")
            if not utt.reference_text.strip():
                pseudo_text = self.c.transcriber.transcribe(clip.samples, self.sr).text
                utt = dataclasses.replace(
                    utt, reference_text=pseudo_text, meta={**utt.meta, "reference_source": PSEUDO}
                )
                ref_source = PSEUDO
            res.utterances.append(utt)
            res.inputs.append(
                InputInfo(
                    file=utt.audio_path.name if stage == "main" else utt.meta.get("name", ""),
                    duration_s=round(clip.duration, 2),
                    reference_source=ref_source,
                    segments_source=utt.meta.get("segments_source", "none"),
                    krisp_match=utt.meta.get("krisp_match"),
                )
            )
            res.audio[utt.key] = {}
            res.words[utt.key] = {}
            raw_silence, raw_halluc, no_speech = self._stream_checks(utt, clip.samples, probe)
            raw_extra = {
                "onset_loss_db": 0.0,
                "digital_silence_pct": raw_silence,
                "halluc_words": raw_halluc,
                "no_speech_s": no_speech,
            }
            for spec in options:
                frac = span[0] + (span[1] - span[0]) * done / steps
                notify(frac, f"{stage}: {utt.audio_path.name}: {spec.label}")
                done += 1
                placements = self._placements(spec)
                if spec.enhancer is None:
                    reason = spec.unavailable_reason or "not available"
                    res.rows += [
                        FileMeasurement(utt.key, spec.name, p, STATUS_UNAVAILABLE, reason)
                        for p in placements
                    ]
                    continue
                try:
                    enhanced, rtf = self._enhance(spec, clip, digest)
                except EnhancerUnavailableError as exc:
                    reason = spec.unavailable_reason or str(exc)
                    res.rows += [
                        FileMeasurement(utt.key, spec.name, p, STATUS_UNAVAILABLE, reason)
                        for p in placements
                    ]
                    continue
                except Exception as exc:
                    log.exception("option failed", extra={"file": utt.key, "option": spec.name})
                    res.rows += [
                        FileMeasurement(
                            utt.key, spec.name, p, STATUS_FAILED, f"{type(exc).__name__}: {exc}"
                        )
                        for p in placements
                    ]
                    continue
                res.audio[utt.key][spec.name] = enhanced
                if spec.name == "raw":
                    row, tr = self._measure(
                        utt, "raw", NO_ISOLATION, clip.samples, raw_regions, rtf, raw_extra
                    )
                    res.rows.append(row)
                    res.words[utt.key][f"raw/{NO_ISOLATION}"] = tr.words
                    continue
                enh_probs = self._probs(enhanced)
                res.probs.setdefault(spec.name, {})[utt.key] = enh_probs
                enh_regions = self._regions(enh_probs)
                silence, halluc, _ = self._stream_checks(utt, enhanced, probe)
                onset = diag.onset_loss_db(
                    clip.samples, enhanced, self.sr, utt.segments, onset_window
                )
                enh_extra = {
                    "onset_loss_db": onset,
                    "digital_silence_pct": silence,
                    "halluc_words": halluc,
                    "no_speech_s": no_speech,
                }
                for name in placements:
                    where = get_placement(name)
                    row, tr = self._measure(
                        utt,
                        spec.name,
                        name,
                        where.stt_source(clip.samples, enhanced),
                        where.vad_source(raw_regions, enh_regions),
                        rtf,
                        {**where.stt_source(raw_extra, enh_extra), "onset_loss_db": onset},
                    )
                    res.rows.append(row)
                    res.words[utt.key][f"{spec.name}/{name}"] = tr.words
            log.info("picker file done", extra={"file": utt.key, "stage": stage})
        return res

    def _telephony_utterances(self, utterances: Sequence[Utterance]) -> list[Utterance]:
        assert self.c.channel is not None
        out: list[Utterance] = []
        folder = self.cfg.cache_dir / "telephony" / self.c.channel.name
        for utt in utterances:
            digest = file_sha256(utt.audio_path)
            path = folder / f"{digest[:24]}.wav"
            if not path.exists():
                samples = load_audio(utt.audio_path, self.sr)
                save_audio(path, self.c.channel.apply(samples, self.sr), self.sr)
            # Krisp's published outputs are for the wideband files, so drop the match here.
            meta = {
                k: v for k, v in utt.meta.items() if k != "krisp_match" and not k.startswith("ref:")
            }
            meta["name"] = utt.audio_path.name
            out.append(dataclasses.replace(utt, audio_path=path, meta=meta))
        return out
