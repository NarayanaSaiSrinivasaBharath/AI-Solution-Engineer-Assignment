"""Checks on user-supplied text before it reaches a prompt.

These reject bad input with a clear message. They never edit the text, because evidence
quotes are later matched against exactly what the user entered.
"""

from __future__ import annotations

import re
from pathlib import Path

MAX_AD_CHARS = 10_000
MAX_SOURCE_CHARS = 100_000

# Characters the model reads but the reviewer cannot see, so they could hide instructions:
# control characters (except tab and line breaks), soft hyphens, zero-width and direction marks,
# and the Unicode "tag" and supplementary variation-selector blocks.
# The zero-width joiner (U+200D) and U+FE0F stay allowed, because ordinary emoji use them.
_HIDDEN = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u180e\u200b\u200c\u200e\u200f"
    "\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e01ef]"
)


class InputError(Exception):
    """The user's input, or a file the app needs, cannot be processed. Not an LLM failure and not a finding."""


def read_app_file(path: Path, label: str) -> str:
    """Read a file that ships with the app, with a clear error if it is missing or damaged."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"The {label} file ({path.name}) is missing or unreadable. Restore it from the repository.") from exc


def validate_text(text: str, *, label: str, max_chars: int) -> None:
    if not text.strip():
        raise InputError(f"The {label} is empty.")
    if len(text) > max_chars:
        raise InputError(f"The {label} is too long: {len(text):,} characters (limit {max_chars:,}).")
    hidden = _HIDDEN.search(text)
    if hidden:
        before = text[: hidden.start()].split()
        place = f'after "{before[-1]}"' if before else "at the start"
        raise InputError(
            f"The {label} contains an invisible character (U+{ord(hidden.group()):04X}) {place}. "
            "Retype that part and try again."
        )
