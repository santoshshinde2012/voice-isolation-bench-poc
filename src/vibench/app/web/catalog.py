"""Catalog of presets, scenarios, and enterprise inputs for the control rail.

Read from the typed bench config. Nothing here starts a run.
"""

from __future__ import annotations

from vibench.app.web.models import Catalog, NamedChoice, PresetInfo
from vibench.config import BenchConfig
from vibench.picker.enterprise import REQUIREMENTS
from vibench.picker_config import SCENARIOS

SCENARIO_LABELS = {
    "any": "Any environment",
    "phone": "Phone calls",
    "call_center": "Call center",
    "open_office": "Open office",
}


def catalog_from_config(cfg: BenchConfig) -> Catalog:
    """Choices the UI can offer without importing the benchmark runner."""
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
        voice_budget_ms=300,
    )
