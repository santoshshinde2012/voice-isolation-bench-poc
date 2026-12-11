from vibench.audio import Segment
from vibench.picker import diff
from vibench.transcribe.base import Word


def norm(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalpha() or c.isspace())


SEGS = [
    Segment(0.0, 3.0, "primary"),
    Segment(3.0, 5.0, "secondary"),
    Segment(5.0, 7.0, "noise"),
]


def test_word_diff_tags_every_kind() -> None:
    words = [
        Word("Hello", 0.1, 0.4),
        Word("word", 0.5, 0.8),  # "world" misheard
        Word("today", 1.0, 1.3),
        Word("weather", 3.5, 3.9),  # bystander
        Word("Thanks!", 5.5, 5.9),  # silence hallucination
    ]
    tokens = diff.word_diff("hello world today, friend", words, SEGS, norm)
    tags = [(t.tag, t.text) for t in tokens]
    assert ("ok", "hello") in tags and ("ok", "today") in tags
    assert ("missing", "world") in tags and ("wrong", "word") in tags
    assert ("missing", "friend") in tags
    assert ("bystander", "weather") in tags and ("hallucination", "thanks") in tags
    c = diff.counts(tokens)
    assert c["missing"] == 2 and c["bystander"] == 1 and c["hallucination"] == 1


def test_renderers_escape_and_mark() -> None:
    tokens = [diff.Token("ok", "a"), diff.Token("missing", "<b>"), diff.Token("bystander", "c")]
    html = diff.to_html(tokens)
    assert "&lt;b&gt;" in html and "line-through" in html
    assert diff.to_markdown(tokens) == "a ~~<b>~~ **c**"
    assert "dropped word" in diff.legend_html()
