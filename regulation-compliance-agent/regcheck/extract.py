"""Stage A: turn a regulatory source into a verified RuleSet.

source text -> LLM (ExtractionOutput) -> code assigns IDs -> code verifies citations
-> code lists the provisions that gave no rule -> RuleSet
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from regcheck.llm import LLMClient
from regcheck.models import ExtractedRule, ExtractionOutput, ProvisionGap, Rule, RuleSet, SkippedProvision
from regcheck.prompts import Prompt, load_prompt
from regcheck.validation import MAX_SOURCE_CHARS, read_app_file, validate_text
from regcheck.verify import check_citation, cites, drop_citation_label, uncovered_provisions

DEFAULT_SOURCE = Path(__file__).resolve().parent.parent / "data" / "bcobs_2.txt"
DEFAULT_PROMPT = "extraction_v4"

# Told to the evaluation model so it can judge scope. Without it, the model sees only rules.
# Hand-written summary of BCOBS 1.1.1R, 1.1.1AR, 2.1.3R and 2.1.3AR; update it with the source.
SOURCE_SCOPE = (
    "FCA Handbook, BCOBS 2.2 (The fair, clear and not misleading rule) and BCOBS 2.3 (Other "
    "general requirements for communications and financial promotions). BCOBS is the Banking: "
    "Conduct of Business sourcebook. It covers communications about retail banking (deposit "
    "accounts), payment services and electronic money. It does not cover investments, "
    "insurance, lending other than overdrafts, or cryptoassets."
)

SYSTEM = "You are a careful regulatory compliance analyst. Follow the output schema exactly."


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_source(path: Path = DEFAULT_SOURCE) -> str:
    return read_app_file(path, "regulatory source")


def _verified_rule(extracted: ExtractedRule, rule_id: str, source_text: str) -> Rule:
    """Attach the code-assigned ID and check the model's citation against the source."""
    citation = drop_citation_label(extracted.provision_id)
    check = check_citation(extracted.source_quote, citation, extracted.provision_type, source_text)
    fields = extracted.model_dump()
    fields["provision_id"] = citation
    # The source's printed R/G label wins over the model's; the mismatch stays in the issues.
    fields["provision_type"] = check.source_type or extracted.provision_type
    return Rule(
        **fields,
        rule_id=rule_id,
        quote_verified=check.quote_verified,
        provision_verified=check.provision_verified,
        verification_issues=check.issues,
    )


def _coverage_gaps(
    rules: list[Rule], skipped: list[SkippedProvision], source_text: str
) -> list[ProvisionGap]:
    """What the source contains that no verified rule cites.

    Not every provision needs a rule, so a gap is a question for the reviewer, not an error.
    The model's reason is shown beside it but never settles it.
    """
    citations = [(r.provision_id, r.source_quote) for r in rules if r.provision_verified]
    gaps = []
    for provision, label in uncovered_provisions(citations, source_text):
        reasons = [s.reason for s in skipped if cites(s.provision_id, provision, label)]
        gaps.append(
            ProvisionGap(
                reference=f"{provision.provision_id}{provision.provision_type}" + (f"({label})" if label else ""),
                text=provision.paragraphs[label] if label else provision.text,
                model_reason=reasons[0] if reasons else None,
            )
        )
    return gaps


def extract_rules(
    client: LLMClient, source_text: str, prompt: Prompt | None = None
) -> RuleSet:
    validate_text(source_text, label="regulatory source", max_chars=MAX_SOURCE_CHARS)
    prompt = prompt or load_prompt(DEFAULT_PROMPT)
    output = client.generate(
        system=SYSTEM, user=prompt.render(source_text=source_text), schema=ExtractionOutput
    )
    rules = [
        _verified_rule(extracted, f"R{i:02d}", source_text)  # ID set by code (decision 6)
        for i, extracted in enumerate(output.rules, start=1)
    ]
    return RuleSet(
        source_sha256=sha256_text(source_text),
        prompt_version=prompt.version,
        model_name=client.model_name,
        rules=rules,
        gaps=_coverage_gaps(rules, output.skipped_provisions, source_text),
    )
