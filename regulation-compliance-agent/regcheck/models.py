"""Data contracts for the pipeline.

Two kinds of model live here, kept deliberately separate:

* LLM-facing models (``ExtractedRule``, ``ExtractionOutput``, ``LLMFinding``,
  ``EvaluationOutput``) describe exactly what we ask the model to return.
  They contain no fields the model should not control.
* Code-side models (``Rule``, ``RuleSet``, ``Finding``, ``Report``) add the
  fields that only deterministic code may set: rule IDs, quote-verification
  results, human selection, and the ``evaluation_failed`` status.

Pydantic validates *shape* (types, allowed values, required fields). It does
not prove a rule is a correct reading of the regulation. Semantic checks
(quotes really exist, every rule was evaluated) live in later modules.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Bump whenever a model below changes shape. Part of the rule-set cache key,
# because a schema change can change what extraction produces.
SCHEMA_VERSION = "1"

ProvisionType = Literal["R", "G"]  # R = binding rule, G = guidance

LLMStatus = Literal[
    "potential_concern",
    "no_concern_identified",
    "insufficient_evidence",
    "not_applicable",
]
# Code-only status: set when the model failed to return a finding for a rule.
# Never offered to the model, so it cannot be "chosen" to dodge a rule.
FindingStatus = Literal[
    "potential_concern",
    "no_concern_identified",
    "insufficient_evidence",
    "not_applicable",
    "evaluation_failed",
]


class _LLMModel(BaseModel):
    """Base for model-facing schemas: strict, so schema drift fails loudly."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --------------------------------------------------------------------------
# Stage A: rule extraction
# --------------------------------------------------------------------------


class ExtractedRule(_LLMModel):
    """One atomic, individually testable rule, as returned by the model."""

    provision_id: str = Field(min_length=1, description="e.g. 'BCOBS 2.3.1AR(1)'")
    provision_type: ProvisionType
    source_quote: str = Field(
        min_length=1, description="Verbatim text from the source supporting this rule"
    )
    requirement: str = Field(min_length=1, description="Plain-English statement of the rule")
    test_question: str = Field(
        min_length=1, description="Yes/no question to ask of a piece of marketing copy"
    )
    applies_when: str = Field(min_length=1, description="Conditions under which the rule applies")
    evidence_needed: Optional[str] = Field(
        default=None,
        description="Facts outside the copy needed to decide (null if none)",
    )


class ExtractionOutput(_LLMModel):
    rules: list[ExtractedRule] = Field(min_length=1)


class Rule(ExtractedRule):
    """An extracted rule plus fields only code may set."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rule_id: str = Field(pattern=r"^R\d{2,3}$")  # assigned by code, not the model
    quote_verified: bool = False  # set by verify step
    included: bool = True  # human reviewer can exclude a rule


class RuleSet(BaseModel):
    """Rules extracted from one source, tagged with everything that produced them."""

    source_sha256: str = Field(min_length=64, max_length=64)
    prompt_version: str
    model_name: str
    schema_version: str = SCHEMA_VERSION
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    rules: list[Rule] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_rule_ids(self) -> "RuleSet":
        ids = [r.rule_id for r in self.rules]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate rule_id(s): {dupes}")
        return self

    @property
    def cache_key(self) -> str:
        return make_cache_key(
            self.source_sha256, self.prompt_version, self.model_name, self.schema_version
        )

    @property
    def included_rules(self) -> list[Rule]:
        return [r for r in self.rules if r.included]


def make_cache_key(
    source_sha256: str, prompt_version: str, model_name: str, schema_version: str = SCHEMA_VERSION
) -> str:
    """Rules are only reusable if source, prompt, model AND schema are unchanged."""
    return f"{source_sha256}|{prompt_version}|{model_name}|{schema_version}"


# --------------------------------------------------------------------------
# Stage B: marketing evaluation
# --------------------------------------------------------------------------


class ScopeAssessment(_LLMModel):
    """Report-level check: does this source even cover what the ad promotes?"""

    product_type: str = Field(min_length=1)
    source_covers_product: Literal["yes", "no", "unclear"]
    note: str = Field(min_length=1)


class LLMFinding(_LLMModel):
    rule_id: str
    status: LLMStatus
    marketing_evidence: list[str] = Field(
        default_factory=list, description="Verbatim quotes from the marketing copy"
    )
    reasoning: str = Field(min_length=1)
    missing_information: Optional[str] = None


class EvaluationOutput(_LLMModel):
    scope_assessment: ScopeAssessment
    findings: list[LLMFinding]


class EvidenceCheck(BaseModel):
    quote: str
    verified: bool


class Finding(BaseModel):
    """A finding after code-side checks. One per evaluated rule."""

    rule_id: str
    status: FindingStatus
    evidence: list[EvidenceCheck] = Field(default_factory=list)
    reasoning: str
    missing_information: Optional[str] = None


class Report(BaseModel):
    rule_set_key: str
    ad_sha256: str
    model_name: str
    scope_assessment: Optional[ScopeAssessment]
    findings: list[Finding]
    coverage_issues: list[str] = Field(
        default_factory=list,
        description="Problems found by the coverage check (missing/duplicate/unknown rule IDs)",
    )
