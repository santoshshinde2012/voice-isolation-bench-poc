"""Pipeline diagram and side-by-side listening players."""

from __future__ import annotations

from collections.abc import Mapping

from vibench.app.web.models import (
    ArchitectureView,
    DiffView,
    FlowStep,
    ListenFile,
    PlayerView,
    SettingItem,
    TokenView,
)
from vibench.app.web.present_fields import AssetLinks, _count
from vibench.picker import architecture as arch
from vibench.picker.service import SavedRun


def _architecture(run: SavedRun) -> ArchitectureView | None:
    plan = run.meta.get("plan")
    if not isinstance(plan, dict) or "isolation" not in plan:
        return None
    steps = [
        FlowStep(title=stage, receives=receives, emphasis=stage.startswith("Isolation"))
        for stage, receives in arch.flow(plan)
    ]
    settings = [SettingItem(label=label, value=value) for label, value in arch.settings(plan)]
    downloads = [
        path.name
        for path in run.downloads()
        if path.suffix.lower() in {".yaml", ".yml", ".json", ".py"}
    ]
    notes = plan.get("notes")
    return ArchitectureView(
        steps=steps,
        settings=settings,
        notes=[str(note) for note in notes] if isinstance(notes, list) else [],
        downloads=downloads,
    )


def _listen(run: SavedRun, links: AssetLinks, best_option: str | None) -> list[ListenFile]:
    audio = run.meta.get("audio")
    options = run.meta.get("options")
    diffs = run.meta.get("diffs")
    if not isinstance(audio, dict) or not isinstance(options, dict):
        return []
    diff_map = diffs if isinstance(diffs, dict) else {}
    names = sorted(
        (str(name) for name in options),
        key=lambda name: (name != "raw", name != best_option, list(options).index(name)),
    )
    files: list[ListenFile] = []
    for stem, by_option in audio.items():
        if not isinstance(by_option, dict):
            continue
        players: list[PlayerView] = []
        for name in names:
            recommended = name == best_option and name != "raw"
            role = "raw" if name == "raw" else "recommended" if recommended else "other"
            label = str(options.get(name, name))
            if recommended:
                label = f"{label} (recommended)"
            url = links.audio(str(stem), name) if name in by_option else None
            players.append(
                PlayerView(
                    option=name,
                    label=label,
                    url=url,
                    recommended=recommended,
                    role=role,
                )
            )
        views: list[DiffView] = []
        raw_views = diff_map.get(stem)
        if isinstance(raw_views, list):
            for view in raw_views:
                if not isinstance(view, dict):
                    continue
                tokens_raw = view.get("tokens")
                tokens = (
                    [
                        TokenView(tag=str(pair[0]), text=str(pair[1]))
                        for pair in tokens_raw
                        if isinstance(pair, (list, tuple)) and len(pair) == 2
                    ]
                    if isinstance(tokens_raw, list)
                    else []
                )
                raw_counts = view.get("counts")
                counts: Mapping[str, object] = raw_counts if isinstance(raw_counts, dict) else {}
                wrong = _count(counts, "wrong") + _count(counts, "extra")
                summary = (
                    f"{_count(counts, 'missing')} dropped, {wrong} wrong or extra, "
                    f"{_count(counts, 'bystander')} bystander, "
                    f"{_count(counts, 'hallucination')} in silence"
                )
                views.append(
                    DiffView(
                        label=str(view.get("label") or ""),
                        config_id=str(view.get("config_id") or ""),
                        summary=summary,
                        tokens=tokens,
                    )
                )
        files.append(ListenFile(stem=str(stem), file=f"{stem}.wav", players=players, diffs=views))
    return files
