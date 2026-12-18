"""Text from the ad or the model is shown literally (offline)."""

from views.common import STATUS_LABEL, STATUS_SHORT, highlight, plain, shorten


def test_plain_escapes_markdown_and_flattens_lines():
    assert plain("![x](http://a.b/c.png)") == r"\!\[x\]\(http\:\/\/a\.b\/c\.png\)"
    assert plain("one\n\n# two") == r"one \# two"
    assert plain("£2.50 à partir") == r"£2\.50 à partir"


def test_highlight_escapes_html_and_merges_overlapping_quotes():
    assert highlight("<b>trust mark</b> ok", ["trust mark", "mark"]) == (
        "&lt;b&gt;<mark>trust mark</mark>&lt;/b&gt; ok"
    )


def test_highlight_without_matches_returns_the_whole_text():
    assert highlight("a & b", ["zzz"]) == "a &amp; b"


def test_shorten_cuts_at_a_word():
    assert shorten("short  text", 20) == "short text"
    assert shorten("one two, three", 9) == "one two…"


def test_every_status_has_a_group_on_the_results_page():
    assert set(STATUS_SHORT) == set(STATUS_LABEL)
