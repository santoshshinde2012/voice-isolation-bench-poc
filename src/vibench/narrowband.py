"""8 kHz narrowband telephony stress check (PSTN / G.711 reality).

Most enterprise voice traffic still arrives over PSTN or SIP trunks as 8 kHz G.711. The
check runs each isolation option on real wideband recordings in three ways:

- ``wideband``: 16 kHz audio, isolation on it (what a WebRTC or app caller sends).
- ``codec_then_isolate``: the call crosses a G.711 channel first and the isolator runs on
  the narrowband audio, server side (a voice agent behind a SIP trunk).
- ``isolate_then_codec``: the isolator runs on the caller's device, then the call crosses
  the G.711 channel (a softphone or app with on-device isolation).

Raw audio is scored as ``wideband`` and ``codec`` (no isolation). Paid remote isolators are
read from the saved benchmark outputs only, so the check never spends API time: their
``codec_then_isolate`` arm needs live narrowband input and is reported as not measured.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from vibench.audio import AudioClip, FloatArray, load_audio
from vibench.datasets.base import Utterance
from vibench.enhancers.base import Enhancer, EnhancerUnavailableError
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.raw import RAW
from vibench.picker.telephony import ChannelSimulator
from vibench.results import CsvSink
from vibench.stream_scorer import StreamScorer

log = logging.getLogger(__name__)

WIDEBAND = "wideband"
CODEC = "codec"
CODEC_THEN_ISOLATE = "codec_then_isolate"
ISOLATE_THEN_CODEC = "isolate_then_codec"

MODE_LABELS = {
    WIDEBAND: "16 kHz wideband",
    CODEC: "8 kHz G.711, no isolation",
    CODEC_THEN_ISOLATE: "8 kHz, isolate on server (after codec)",
    ISOLATE_THEN_CODEC: "8 kHz, isolate on device (before codec)",
}


@dataclass(frozen=True)
class NarrowbandDeps:
    scorer: StreamScorer
    channel: ChannelSimulator
    #: Cache of wideband outputs (shared with the main benchmark).
    wide_cache: EnhancedAudioCache
    #: Cache of outputs computed on codec audio (local enhancers only).
    narrow_cache: EnhancedAudioCache
    sample_rate: int = 16000


def modes_for(enhancer: Enhancer, remote: bool) -> list[str]:
    if enhancer.name == RAW:
        return [WIDEBAND, CODEC]
    if remote:
        return [WIDEBAND, ISOLATE_THEN_CODEC]
    return [WIDEBAND, CODEC_THEN_ISOLATE, ISOLATE_THEN_CODEC]


class NarrowbandCheck:
    def __init__(
        self,
        deps: NarrowbandDeps,
        enhancers: Sequence[Enhancer],
        remote_names: Iterable[str] = (),
    ) -> None:
        self.d = deps
        self.enhancers = list(enhancers)
        self.remote = set(remote_names)

    def _audio(self, enh: Enhancer, clip: AudioClip, mode: str) -> FloatArray:
        d = self.d
        if mode == WIDEBAND:
            return d.wide_cache.get(enh, clip)[0]
        if mode == CODEC:
            return d.channel.apply(clip.samples, d.sample_rate)
        if mode == ISOLATE_THEN_CODEC:
            wide = d.wide_cache.get(enh, clip)[0]
            return d.channel.apply(wide, d.sample_rate)
        narrow = clip.with_samples(d.channel.apply(clip.samples, d.sample_rate))
        return d.narrow_cache.get(enh, narrow)[0]

    def run(self, utterances: Iterable[Utterance], out_csv: Path) -> Path:
        sink = CsvSink(out_csv, ("key", "enhancer", "mode"))
        for utt in utterances:
            sr = self.d.sample_rate
            clip = AudioClip(utt.key, load_audio(utt.audio_path, sr), sr)
            for enh in self.enhancers:
                remote = enh.name in self.remote
                for mode in modes_for(enh, remote):
                    key = {"key": utt.key, "enhancer": enh.name, "mode": mode}
                    if sink.done(key):
                        continue
                    try:
                        samples = self._audio(enh, clip, mode)
                    except EnhancerUnavailableError:
                        log.info("narrowband: not available, skipped", extra=key)
                        continue
                    sink.write(
                        {**key, "scenario": utt.condition, **self.d.scorer.score(utt, samples)}
                    )
            log.info("narrowband check", extra={"key": utt.key})
        return sink.path
