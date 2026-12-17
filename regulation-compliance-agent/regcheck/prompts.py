"""Load versioned prompt files from ``prompts/``.

The file stem is the prompt version (``extraction_v1`` -> "extraction_v1"), so editing a
prompt means adding a new file, and the version lands in the rule-set cache key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)


@dataclass(frozen=True)
class Prompt:
    version: str
    template: str

    def render(self, **values: str) -> str:
        # str.replace, not str.format: source text may contain braces.
        out = self.template
        for key, value in values.items():
            out = out.replace("{" + key + "}", value)
        return out


def load_prompt(name: str, directory: Path = PROMPTS_DIR) -> Prompt:
    path = directory / f"{name}.md"
    text = path.read_text(encoding="utf-8")
    return Prompt(version=name, template=_COMMENT.sub("", text).strip())
