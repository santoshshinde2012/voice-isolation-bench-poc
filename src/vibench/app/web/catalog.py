"""Catalog of presets, scenarios, and enterprise inputs for the control rail.

Read from the typed bench config. Nothing here starts a run.
"""

from __future__ import annotations

from collections.abc import Mapping

from vibench.app.web.labels import VOICE_BUDGET_MS
from vibench.app.web.models import Catalog, KrispCapability, NamedChoice, PresetInfo
from vibench.config import BenchConfig
from vibench.krisp_protocol import offline
from vibench.picker.enterprise import REQUIREMENTS
from vibench.picker_config import SCENARIOS

SCENARIO_LABELS = {
    "any": "Any environment",
    "phone": "Phone calls",
    "call_center": "Call center",
    "open_office": "Open office",
}


def _krisp_capability(cfg: BenchConfig, env: Mapping[str, str]) -> KrispCapability:
    picker = cfg.picker
    if "krisp" not in picker.options:
        return KrispCapability(status="disabled")
    model = picker.krisp_api.model
    if offline(env):
        return KrispCapability(status="offline", model=model)
    if not env.get(picker.krisp_api.api_key_env, "").strip():
        return KrispCapability(status="key_required", model=model)
    return KrispCapability(status="ready", model=model)


def catalog_from_config(cfg: BenchConfig, env: Mapping[str, str] | None = None) -> Catalog:
    """Available choices and credentials presence without loading or contacting providers."""
    presets: list[PresetInfo] = []
    for name, preset in cfg.picker.demo_presets.items():
        bits = [preset.kind.replace("_", " ")]
        if preset.budget_ms:
            bits.append(f"budget {preset.budget_ms:g} ms")
        if preset.scenario != "any":
            bits.append(SCENARIO_LABELS.get(preset.scenario, preset.scenario))
        if preset.telephony_check:
            bits.append("8 kHz check")
        presets.append(PresetInfo(name=name, label=preset.label, detail=" · ".join(bits)))
    return Catalog(
        presets=presets,
        scenarios=[
            NamedChoice(id=name, label=SCENARIO_LABELS.get(name, name)) for name in SCENARIOS
        ],
        compliance=[NamedChoice(id=name, label=item.label) for name, item in REQUIREMENTS.items()],
        networks=[
            NamedChoice(id=key, label=profile.label)
            for key, profile in cfg.picker.enterprise.networks.items()
        ],
        default_network=cfg.picker.enterprise.default_network,
        default_monthly_hours=float(cfg.picker.monthly_hours),
        voice_budget_ms=VOICE_BUDGET_MS,
        max_recordings=cfg.picker.max_files,
        krisp=_krisp_capability(cfg, env or {}),
    )
