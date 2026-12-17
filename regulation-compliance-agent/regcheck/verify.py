"""Deterministic checks that a quote really appears in a text.

Used twice: rule ``source_quote`` against the regulation (this checkpoint), and
marketing ``evidence`` against the ad (checkpoint 2). The LLM is never asked
whether its own quote is real.
"""

from __future__ import annotations

import re

# Curly quotes/dashes are normalised, because sources and models differ on them.
_TRANSLATE = str.maketrans(
    {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"}
)


def normalise(text: str) -> str:
    """Whitespace- and typography-insensitive form used for comparison only."""
    return re.sub(r"\s+", " ", text.translate(_TRANSLATE)).strip().casefold()


def quote_in_text(quote: str, text: str) -> bool:
    quote_n = normalise(quote)
    return bool(quote_n) and quote_n in normalise(text)
