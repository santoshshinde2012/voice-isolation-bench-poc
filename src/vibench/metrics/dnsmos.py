from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from vibench.audio import FloatArray
from vibench.metrics.base import METRICS, MetricInput

INPUT_SECONDS = 9.01
# Polynomial mapping from the official DNSMOS P.835 script (non-personalized model).
_P_SIG = np.poly1d([-0.08397278, 1.22083953, 0.0052439])
_P_BAK = np.poly1d([-0.13166888, 1.60915514, -0.39604546])
_P_OVR = np.poly1d([-0.06766283, 1.11546468, 0.04602535])


def dnsmos_windows(audio: FloatArray, sample_rate: int) -> npt.NDArray[np.float32]:
    """Windows exactly as Microsoft's ``dnsmos_local.py`` builds them.

    9.01 s windows with a 1 s hop; audio shorter than one window is repeated. The official
    slicing uses float arithmetic and skips any window that comes out one sample short, so we
    reproduce that to keep scores identical to the reference implementation.
    """
    win = int(INPUT_SECONDS * sample_rate)
    data = audio
    while len(data) < win:
        data = np.append(data, data)
    num_hops = int(np.floor(len(data) / sample_rate) - INPUT_SECONDS) + 1
    windows = []
    for idx in range(num_hops):
        seg = data[int(idx * sample_rate) : int((idx + INPUT_SECONDS) * sample_rate)]
        if len(seg) >= win:
            windows.append(seg)
    return np.asarray(np.stack(windows), dtype=np.float32)


class DnsmosMetric:
    """Microsoft DNSMOS P.835 (SIG, BAK, OVRL), MIT-licensed ONNX model shipped in ``speechmos``.

    Non-intrusive (no clean reference). Same windowing and score mapping as the official
    script, but windows are scored in batched ONNX calls for speed. P.808 is skipped.
    """

    name = "dnsmos"
    needs_transcript = False

    def __init__(self, cache_dir: Path | None = None) -> None:
        self._cache_dir = cache_dir
        self._session: Any = None

    def _load(self) -> Any:
        if self._session is None:
            import onnxruntime as ort
            import speechmos

            model = Path(speechmos.__file__).parent / "dnsmos_models" / "sig_bak_ovr.onnx"
            self._session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        return self._session

    def compute(self, inp: MetricInput) -> dict[str, float]:
        if inp.sample_rate != 16000 or len(inp.enhanced) == 0:
            return {}
        audio = np.clip(inp.enhanced.astype(np.float32), -1.0, 1.0)
        if float(np.max(np.abs(audio))) == 0.0:
            return {}
        session = self._load()
        batch = dnsmos_windows(audio, inp.sample_rate)
        name = session.get_inputs()[0].name
        raw = np.concatenate(
            [session.run(None, {name: batch[i : i + 32]})[0] for i in range(0, len(batch), 32)]
        )
        sig, bak, ovr = raw[:, 0], raw[:, 1], raw[:, 2]
        return {
            "dnsmos_sig": float(np.mean(_P_SIG(sig))),
            "dnsmos_bak": float(np.mean(_P_BAK(bak))),
            "dnsmos_ovrl": float(np.mean(_P_OVR(ovr))),
        }


@METRICS.register("dnsmos")
def _factory(**kwargs: Any) -> DnsmosMetric:
    return DnsmosMetric(**kwargs)
