"""Enterprise readiness: latency budget, capacity and unit economics, compliance gate.

Pure functions over measured numbers (real-time factors and quality from the benchmark or a
picker run) plus labelled inputs from ``EnterpriseConfig`` (list prices with their source
pages, network and CPU-price planning assumptions). Nothing here calls a network service.

- Latency: algorithmic delay (frame + look-ahead) + compute per frame (RTF x frame, p50 and
  p95 over files) + network round trip for cloud APIs, compared with voice-to-voice budgets.
- Capacity: streams per CPU core = target utilization / RTF; cores and monthly cost at each
  call volume, with the peak factor of the cost config. Cloud APIs: list price x hours.
- Compliance: each requirement is a rule over the deployment's data path (audio egress,
  processing region, license check, vendor attestations); unknown facts are not guessed.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from vibench.picker.models import FileMeasurement, Ranking
from vibench.picker_config import DeploymentProfile, EnterpriseConfig, NetworkProfile

PASS = "pass"
CONDITIONAL = "conditional"
FAIL = "fail"
NOT_MEASURED = "not measured"

STATUS_ORDER = {PASS: 0, NOT_MEASURED: 1, CONDITIONAL: 2, FAIL: 3}


@dataclass(frozen=True)
class Verdict:
    status: str
    note: str


@dataclass(frozen=True)
class RtfStats:
    p50: float
    p95: float
    files: int

    @staticmethod
    def of(values: Sequence[float]) -> RtfStats:
        finite = np.asarray([v for v in values if math.isfinite(v)], dtype=np.float64)
        if not len(finite):
            return RtfStats(math.nan, math.nan, 0)
        return RtfStats(
            float(np.percentile(finite, 50)), float(np.percentile(finite, 95)), len(finite)
        )


@dataclass(frozen=True)
class Quality:
    """Measured quality of one option (lower is better for all three)."""

    wer_pct: float
    false_barge_ins_per_min: float
    bystander_per_min: float


# ------------------------------------------------------------------------------ rules --
Rule = Callable[[DeploymentProfile], Verdict]


def _hipaa(d: DeploymentProfile) -> Verdict:
    if not d.audio_egress:
        return Verdict(PASS, "audio stays in your environment")
    if d.baa_available:
        return Verdict(CONDITIONAL, "audio leaves your network; sign a BAA (Enterprise plan)")
    return Verdict(FAIL, "audio leaves your network and no BAA is offered")


def _pci(d: DeploymentProfile) -> Verdict:
    if not d.audio_egress:
        return Verdict(PASS, "spoken card data never leaves your PCI scope")
    if d.vendor_pci_attested:
        return Verdict(CONDITIONAL, "vendor joins PCI scope; get its attestation in contract")
    return Verdict(FAIL, "spoken card data leaves scope to an unattested vendor")


def _residency(d: DeploymentProfile) -> Verdict:
    if not d.audio_egress:
        return Verdict(PASS, f"processed in {d.processing_region}")
    if "EU" in d.processing_region:
        return Verdict(PASS, f"processed in {d.processing_region}")
    return Verdict(FAIL, f"processed in {d.processing_region}; no in-region option documented")


def _zero_egress(d: DeploymentProfile) -> Verdict:
    if d.audio_egress:
        return Verdict(FAIL, "streams call audio to a cloud endpoint")
    if d.license_network:
        return Verdict(CONDITIONAL, "no audio egress, but license verification uses the network")
    return Verdict(PASS, "runs fully offline")


def _soc2(d: DeploymentProfile) -> Verdict:
    if d.kind == "local_oss":
        return Verdict(PASS, "covered by your own controls (no vendor)")
    if d.vendor_soc2:
        return Verdict(PASS, "vendor SOC 2 Type II report in its Trust Center")
    return Verdict(FAIL, "no vendor SOC 2 report")


@dataclass(frozen=True)
class Requirement:
    name: str
    label: str
    rule: Rule


REQUIREMENTS: dict[str, Requirement] = {
    r.name: r
    for r in (
        Requirement("hipaa", "HIPAA", _hipaa),
        Requirement("pci_dss", "PCI-DSS", _pci),
        Requirement("gdpr_eu_residency", "GDPR / EU data residency", _residency),
        Requirement("zero_egress", "Air-gapped / zero audio egress", _zero_egress),
        Requirement("soc2", "SOC 2", _soc2),
    )
}


# ---------------------------------------------------------------------------- results --
@dataclass(frozen=True)
class LatencyRow:
    deployment: str
    label: str
    algorithmic_ms: float
    compute_p50_ms: float
    compute_p95_ms: float
    network_p50_ms: float
    network_p95_ms: float
    total_p50_ms: float
    total_p95_ms: float
    budget_share_pct: dict[str, float]
    verdict: Verdict


@dataclass(frozen=True)
class VolumeCost:
    minutes: float
    peak_streams: float
    cores: float
    usd_per_month: float
    basis: str


@dataclass(frozen=True)
class CapacityRow:
    deployment: str
    label: str
    rtf_p50: float
    streams_per_core: float
    volumes: tuple[VolumeCost, ...]


@dataclass(frozen=True)
class ComplianceRow:
    deployment: str
    label: str
    cells: dict[str, Verdict]
    overall: str


@dataclass(frozen=True)
class Scorecard:
    deployment: str
    label: str
    dims: dict[str, Verdict]
    overall: str


@dataclass(frozen=True)
class EnterpriseAssessment:
    network: str
    network_label: str
    requirements: tuple[str, ...]
    latency: tuple[LatencyRow, ...]
    capacity: tuple[CapacityRow, ...]
    compliance: tuple[ComplianceRow, ...]
    scorecards: tuple[Scorecard, ...]
    recommended: str | None
    recommendation: str
    assumptions: tuple[str, ...] = ()
    sources: tuple[str, ...] = field(default_factory=tuple)


def worst(statuses: Sequence[str]) -> str:
    return max(statuses, key=lambda s: STATUS_ORDER.get(s, 0)) if statuses else PASS


def _fmt_ms(v: float) -> str:
    return f"{v:.0f} ms" if math.isfinite(v) else "n/a"


# --------------------------------------------------------------------------- latency --
def latency_row(
    key: str,
    d: DeploymentProfile,
    rtf: RtfStats | None,
    network: NetworkProfile,
    cfg: EnterpriseConfig,
) -> LatencyRow:
    if d.kind == "cloud_api":
        compute50 = compute95 = 0.0  # inference runs at the vendor; included in algorithmic
        net50, net95 = network.rtt_p50_ms, network.rtt_p95_ms
    elif rtf is not None and rtf.files:
        compute50, compute95 = rtf.p50 * cfg.frame_ms, rtf.p95 * cfg.frame_ms
        net50 = net95 = 0.0
    else:
        compute50 = compute95 = 0.0  # vendor-stated figure already includes compute
        net50 = net95 = 0.0
    total50 = d.algorithmic_ms + compute50 + net50
    total95 = d.algorithmic_ms + compute95 + net95
    shares = {f"{b:g}": 100.0 * total95 / b for b in cfg.budgets_ms}
    tight = min(cfg.budgets_ms)
    share = total95 / tight
    if share <= cfg.stage_share_warn:
        status = PASS
    elif share <= cfg.stage_share_fail:
        status = CONDITIONAL
    else:
        status = FAIL
    note = f"p95 {_fmt_ms(total95)} = {100 * share:.0f}% of a {tight:g} ms voice-to-voice budget"
    if d.kind == "on_prem_sdk":
        note += " (vendor-stated latency; benchmark the SDK on your CPU)"
    return LatencyRow(
        key,
        d.label,
        d.algorithmic_ms,
        compute50,
        compute95,
        net50,
        net95,
        total50,
        total95,
        shares,
        Verdict(status, note),
    )


# -------------------------------------------------------------------------- capacity --
def capacity_row(
    key: str,
    d: DeploymentProfile,
    rtf: RtfStats | None,
    cfg: EnterpriseConfig,
    peak_factor: float,
    hours_per_month: float = 730.0,
) -> CapacityRow:
    rtf50 = rtf.p50 if rtf is not None and rtf.files else math.nan
    per_core = cfg.target_utilization / rtf50 if math.isfinite(rtf50) and rtf50 > 0 else math.nan
    volumes: list[VolumeCost] = []
    for minutes in cfg.volumes_minutes:
        peak = minutes / (hours_per_month * 60.0) * peak_factor
        hours = minutes / 60.0
        if d.kind == "cloud_api" and d.usd_per_audio_hour is not None:
            usd = hours * d.usd_per_audio_hour
            basis = f"list price ${d.usd_per_audio_hour:g}/audio h"
            if d.alt_usd_per_audio_hour is not None:
                alt = max(d.alt_plan_minimum_usd, hours * d.alt_usd_per_audio_hour)
                if alt < usd:
                    usd = alt
                    basis = (
                        f"list price ${d.alt_usd_per_audio_hour:g}/audio h, "
                        f"${d.alt_plan_minimum_usd:g} monthly minimum"
                    )
            volumes.append(
                VolumeCost(minutes, peak, math.nan, usd, basis + "; no CPU on your side")
            )
        elif math.isfinite(per_core):
            cores = peak / per_core
            usd = cores * cfg.vcpu_usd_per_month
            volumes.append(
                VolumeCost(
                    minutes,
                    peak,
                    cores,
                    usd,
                    f"measured RTF; vCPU at ${cfg.vcpu_usd_per_month:g}/month",
                )
            )
        else:
            volumes.append(
                VolumeCost(minutes, peak, math.nan, math.nan, d.price_note or "not measured here")
            )
    return CapacityRow(key, d.label, rtf50, per_core, tuple(volumes))


# ------------------------------------------------------------------------ compliance --
def compliance_row(key: str, d: DeploymentProfile, requirements: Sequence[str]) -> ComplianceRow:
    names = list(requirements) or list(REQUIREMENTS)
    cells = {n: REQUIREMENTS[n].rule(d) for n in names if n in REQUIREMENTS}
    selected = [cells[n].status for n in requirements if n in cells]
    return ComplianceRow(key, d.label, cells, worst(selected) if selected else PASS)


# ------------------------------------------------------------------------- scorecard --
def quality_verdict(q: Quality | None, raw: Quality | None, proxy: bool) -> Verdict:
    if q is None or raw is None:
        return Verdict(NOT_MEASURED, "no measured quality for this option")
    if not all(
        math.isfinite(value)
        for item in (q, raw)
        for value in (item.wer_pct, item.false_barge_ins_per_min)
    ):
        return Verdict(NOT_MEASURED, "quality needs WER and false barge-ins for both options")
    suffix = " (measured through the Krisp API, same VIVA line-up)" if proxy else ""
    fewer_cuts = q.false_barge_ins_per_min < raw.false_barge_ins_per_min
    wer_ok = q.wer_pct <= raw.wer_pct
    text = (
        f"WER {q.wer_pct:.1f}% vs raw {raw.wer_pct:.1f}%, false barge-ins "
        f"{q.false_barge_ins_per_min:.2f} vs {raw.false_barge_ins_per_min:.2f}/min{suffix}"
    )
    if fewer_cuts and wer_ok:
        return Verdict(PASS, text)
    if fewer_cuts:
        return Verdict(CONDITIONAL, text + "; use the split path where WER rises")
    return Verdict(FAIL, text)


def reliability_verdict(d: DeploymentProfile) -> Verdict:
    if d.kind == "cloud_api":
        return Verdict(
            CONDITIONAL,
            "depends on WAN and vendor uptime; wrap in the circuit breaker with local fallback",
        )
    if d.kind == "on_prem_sdk":
        return Verdict(PASS, "in-process; no network on the audio path")
    return Verdict(PASS, "in-process; you own patching and model updates")


def integration_verdict(d: DeploymentProfile) -> Verdict:
    if d.native_integration:
        return Verdict(PASS, d.integration)
    return Verdict(CONDITIONAL, d.integration or "custom integration")


def cost_verdict(row: CapacityRow) -> Verdict:
    top = row.volumes[-1] if row.volumes else None
    if top is None or not math.isfinite(top.usd_per_month):
        return Verdict(NOT_MEASURED, top.basis if top else "no volume configured")
    return Verdict(PASS, f"about ${top.usd_per_month:,.0f}/month at {top.minutes:,.0f} min")


# -------------------------------------------------------------------------- assemble --
def assess(
    cfg: EnterpriseConfig,
    rtf: Mapping[str, RtfStats],
    quality: Mapping[str, Quality],
    *,
    requirements: Sequence[str] = (),
    network: str | None = None,
    networks: Mapping[str, NetworkProfile] | None = None,
    peak_factor: float = 3.0,
    available_options: Sequence[str] | None = None,
) -> EnterpriseAssessment:
    """Build the full assessment. ``quality`` is keyed by option name and must include
    ``raw`` for the quality verdicts; ``rtf`` is keyed by benchmark enhancer name."""
    unknown = sorted(set(requirements) - set(REQUIREMENTS))
    if unknown:
        raise ValueError(f"unknown requirements {unknown}; known: {sorted(REQUIREMENTS)}")
    profiles = dict(networks or cfg.networks)
    net_key = network or cfg.default_network
    if net_key not in profiles:
        raise ValueError(f"unknown network profile {net_key!r}; known: {sorted(profiles)}")
    net = profiles[net_key]
    deployments = {
        k: d
        for k, d in cfg.deployments.items()
        if available_options is None or d.option in available_options
    }
    raw_q = quality.get("raw")
    latency, capacity, compliance, cards = [], [], [], []
    for key, d in deployments.items():
        stats = rtf.get(d.rtf_source) if d.rtf_source else None
        lat = latency_row(key, d, stats, net, cfg)
        cap = capacity_row(key, d, stats, cfg, peak_factor)
        comp = compliance_row(key, d, requirements)
        dims = {
            "Quality": quality_verdict(quality.get(d.option), raw_q, d.kind == "on_prem_sdk"),
            "Latency": lat.verdict,
            "Scale and cost": cost_verdict(cap),
            "Compliance": Verdict(
                comp.overall,
                "; ".join(
                    f"{REQUIREMENTS[n].label}: {v.note}"
                    for n, v in comp.cells.items()
                    if n in requirements
                )
                or "no requirement selected",
            ),
            "Reliability": reliability_verdict(d),
            "Integration": integration_verdict(d),
        }
        latency.append(lat)
        capacity.append(cap)
        compliance.append(comp)
        cards.append(Scorecard(key, d.label, dims, worst([v.status for v in dims.values()])))
    recommended, text = _recommend(cards, quality, deployments, requirements)
    assumptions = (
        f"Network: {net.label}, RTT p50 {net.rtt_p50_ms:g} ms / p95 {net.rtt_p95_ms:g} ms "
        f"({net.basis}).",
        f"Compute latency = real-time factor x {cfg.frame_ms:g} ms frame (offline RTF, this "
        "machine).",
        f"Capacity: {cfg.target_utilization:.0%} target CPU utilization, peak factor "
        f"{peak_factor:g}; vCPU {cfg.vcpu_price_basis}.",
        "Cloud prices are public list prices; SDK pricing is an Enterprise quote, not shown.",
    )
    sources = tuple(sorted({s for d in deployments.values() for s in d.sources}))
    return EnterpriseAssessment(
        net_key,
        net.label,
        tuple(requirements),
        tuple(latency),
        tuple(capacity),
        tuple(compliance),
        tuple(cards),
        recommended,
        text,
        assumptions,
        sources,
    )


def _recommend(
    cards: Sequence[Scorecard],
    quality: Mapping[str, Quality],
    deployments: Mapping[str, DeploymentProfile],
    requirements: Sequence[str],
) -> tuple[str | None, str]:
    blocking = ("Compliance", "Latency")
    ok = [c for c in cards if all(c.dims[b].status != FAIL for b in blocking)]
    if not ok:
        return None, "No deployment meets the selected requirements and latency budget."
    candidates = [c for c in ok if c.dims["Quality"].status in (PASS, CONDITIONAL)]
    if not candidates:
        if any(c.dims["Quality"].status == FAIL for c in ok):
            return None, "No eligible deployment met the minimum quality criteria."
        return None, "No eligible deployment has enough quality data for a recommendation."

    def key(c: Scorecard) -> tuple[int, int, float, int]:
        q = quality.get(deployments[c.deployment].option)
        fbi = q.false_barge_ins_per_min if q else math.inf
        wer = q.wer_pct if q else math.inf
        return (
            STATUS_ORDER[c.dims["Compliance"].status],
            STATUS_ORDER[c.dims["Quality"].status],
            fbi + wer / 10.0,
            STATUS_ORDER[c.overall],
        )

    best = min(candidates, key=key)
    text = f"{best.label}."
    if best.dims["Compliance"].status != PASS:
        text += f" Condition: {best.dims['Compliance'].note}."
    excluded = []
    for card in cards:
        failed = [dim.lower() for dim in (*blocking, "Quality") if card.dims[dim].status == FAIL]
        if failed:
            excluded.append(f"{card.label} ({', '.join(failed)})")
    if excluded:
        text += " Ruled out: " + "; ".join(excluded) + "."
    return best.deployment, text


# ------------------------------------------------------------------- picker adapters --
def rtf_from_rows(rows: Sequence[FileMeasurement]) -> dict[str, RtfStats]:
    """Per-option RTF distribution from a picker run (one value per file)."""
    by_option: dict[str, dict[str, float]] = {}
    for m in rows:
        if math.isfinite(m.rtf):
            by_option.setdefault(m.option, {})[m.file] = m.rtf
    return {k: RtfStats.of(list(v.values())) for k, v in by_option.items()}


def quality_from_ranking(ranking: Ranking) -> dict[str, Quality]:
    """Best-scored placement of each option (the ranking is already sorted)."""
    out: dict[str, Quality] = {}
    for r in ranking.eligible:
        s = r.summary
        if s.option in out or not math.isfinite(s.wer_pct):
            continue
        out[s.option] = Quality(s.wer_pct, s.false_barge_ins_per_min, s.bystander_per_min)
    return out
