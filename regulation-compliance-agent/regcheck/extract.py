"""Stage A: turn a regulatory source into a verified RuleSet.

source text -> LLM (ExtractionOutput) -> code assigns IDs -> code verifies quotes -> RuleSet
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from regcheck.llm import LLMClient
from regcheck.models import ExtractionOutput, Rule, RuleSet
from regcheck.prompts import Prompt, load_prompt
from regcheck.verify import quote_in_text

DEFAULT_SOURCE = Path(__file__).resolve().parent.parent / "data" / "bcobs_2_2.txt"
DEFAULT_PROMPT = "extraction_v1"

SYSTEM = "You are a careful regulatory compliance analyst. Follow the output schema exactly."


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_source(path: Path = DEFAULT_SOURCE) -> str:
    return path.read_text(encoding="utf-8")


def extract_rules(
    client: LLMClient, source_text: str, prompt: Prompt | None = None
) -> RuleSet:
    prompt = prompt or load_prompt(DEFAULT_PROMPT)
    output = client.generate(
        system=SYSTEM, user=prompt.render(source_text=source_text), schema=ExtractionOutput
    )
    rules = [
        Rule(
            **extracted.model_dump(),
            rule_id=f"R{i:02d}",  # code-assigned, deterministic (decision 6)
            quote_verified=quote_in_text(extracted.source_quote, source_text),
        )
        for i, extracted in enumerate(output.rules, start=1)
    ]
    return RuleSet(
        source_sha256=sha256_text(source_text),
        prompt_version=prompt.version,
        model_name=client.model_name,
        rules=rules,
    )
