"""Load versioned prompt files from ``prompts/``.

The file stem is the prompt version (``extraction_v1`` -> "extraction_v1"), so editing a
prompt means adding a new file, and the version lands in the rule-set cache key.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from pathlib import Path

from regcheck.validation import read_app_file

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


@dataclass(frozen=True)
class Prompt:
    version: str
    template: str

    def render(self, **values: str) -> str:
        """Fill the template in a single pass.

        * One pass, so a placeholder inside an inserted value (an ad containing
          ``{rules_json}``) stays literal text and is never substituted again.
        * ``{boundary}`` is filled with a random token used in the data tags. Text that
          contains ``</marketing_copy>`` cannot close a tag whose name it cannot guess.
        * A missing or unexpected value is a bug in our code, so it fails loudly.
        """
        expected = set(_PLACEHOLDER.findall(self.template)) - {"boundary"}
        if expected != set(values):
            raise ValueError(
                f"Prompt {self.version}: expected values {sorted(expected)}, got {sorted(values)}"
            )
        boundary = secrets.token_hex(8)
        while any(boundary in value for value in values.values()):
            boundary = secrets.token_hex(8)
        filled = {**values, "boundary": boundary}
        return _PLACEHOLDER.sub(lambda match: filled[match.group(1)], self.template)


def load_prompt(name: str, directory: Path = PROMPTS_DIR) -> Prompt:
    path = directory / f"{name}.md"
    text = read_app_file(path, "prompt")
    return Prompt(version=name, template=_COMMENT.sub("", text).strip())
