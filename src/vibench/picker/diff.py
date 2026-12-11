"""Word-level transcript diff against the reference, with bystander words highlighted."""

from __future__ import annotations

import difflib
import html
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from vibench.audio import Segment
from vibench.picker.diagnostics import NO_SPEECH_LABEL
from vibench.transcribe.base import Word

OK = "ok"
MISSING = "missing"
WRONG = "wrong"
EXTRA = "extra"
BYSTANDER = "bystander"
HALLUCINATION = "hallucination"

Normalizer = Callable[[str], str]

_STYLE = {
    OK: "",
    MISSING: "text-decoration:line-through;color:#b42318;background:#fee4e2",
    WRONG: "color:#b54708;background:#fef0c7",
    EXTRA: "color:#b54708;background:#fef0c7",
    BYSTANDER: "color:#5925dc;background:#ebe9fe;font-weight:600",
    HALLUCINATION: "color:#c11574;background:#fce7f6;font-weight:600",
}

LEGEND = {
    MISSING: "dropped word",
    WRONG: "wrong word",
    EXTRA: "extra word",
    BYSTANDER: "written during bystander speech",
    HALLUCINATION: "written during silence or noise",
}


@dataclass(frozen=True)
class Token:
    tag: str
    text: str


def _where(word: Word, segments: Sequence[Segment]) -> str | None:
    for seg in segments:
        if seg.start <= word.mid < seg.end:
            if seg.has_target:
                return None
            return HALLUCINATION if seg.label == NO_SPEECH_LABEL else BYSTANDER
    return None


def _hyp_tokens(words: Sequence[Word], normalize: Normalizer) -> list[tuple[str, Word]]:
    out: list[tuple[str, Word]] = []
    for w in words:
        for tok in normalize(w.text).split():
            out.append((tok, w))
    return out


def word_diff(
    reference: str,
    words: Sequence[Word],
    segments: Sequence[Segment],
    normalize: Normalizer,
) -> list[Token]:
    """Align hypothesis words to the reference and tag every token."""
    ref = normalize(reference).split()
    hyp = _hyp_tokens(words, normalize)
    matcher = difflib.SequenceMatcher(None, ref, [t for t, _ in hyp], autojunk=False)
    tokens: list[Token] = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            tokens += [Token(OK, t) for t in ref[i1:i2]]
            continue
        tokens += [Token(MISSING, t) for t in ref[i1:i2]]
        default = WRONG if op == "replace" else EXTRA
        for tok, word in hyp[j1:j2]:
            tokens.append(Token(_where(word, segments) or default, tok))
    return tokens


def counts(tokens: Sequence[Token]) -> dict[str, int]:
    out = {tag: 0 for tag in LEGEND}
    for t in tokens:
        if t.tag in out:
            out[t.tag] += 1
    return out


def to_html(tokens: Sequence[Token]) -> str:
    parts = []
    for t in tokens:
        text = html.escape(t.text)
        style = _STYLE.get(t.tag, "")
        if style:
            parts.append(
                f'<span title="{LEGEND.get(t.tag, t.tag)}" '
                f'style="{style};padding:0 2px;border-radius:3px">{text}</span>'
            )
        else:
            parts.append(text)
    return " ".join(parts)


def legend_html() -> str:
    return " ".join(
        f'<span style="{_STYLE[tag]};padding:0 4px;border-radius:3px">{html.escape(label)}</span>'
        for tag, label in LEGEND.items()
    )


def to_markdown(tokens: Sequence[Token]) -> str:
    marks = {MISSING: "~~{}~~", WRONG: "*{}*", EXTRA: "*{}*", BYSTANDER: "**{}**"}
    marks[HALLUCINATION] = "**{}**"
    return " ".join(marks.get(t.tag, "{}").format(t.text) for t in tokens)
