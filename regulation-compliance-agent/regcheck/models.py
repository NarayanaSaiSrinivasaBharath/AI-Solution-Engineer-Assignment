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

import hashlib
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Bump whenever a model below changes shape. Part of the rule-set cache key,
# because a schema change can change what extraction produces.
SCHEMA_VERSION = "4"

ProvisionType = Literal["R", "G"]  # R = binding rule, G = guidance

LLMStatus = Literal[
    "potential_concern",
    "no_concern_identified",
    "insufficient_evidence",
    "not_applicable",
]
# Code-only status: no usable finding (missing, contradictory or without acceptable evidence).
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


class SkippedProvision(_LLMModel):
    """The model's stated reason for leaving a provision out. A claim for the reviewer to judge."""

    provision_id: str = Field(min_length=1, description="e.g. 'BCOBS 2.2.2G'")
    reason: str = Field(min_length=1)


class ExtractionOutput(_LLMModel):
    rules: list[ExtractedRule] = Field(min_length=1)
    skipped_provisions: list[SkippedProvision] = Field(
        default_factory=list, description="Provisions that gave no rule, each with the reason"
    )


class Rule(ExtractedRule):
    """An extracted rule plus fields only code may set."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rule_id: str = Field(pattern=r"^R\d{2,3}$")  # assigned by code, not the model
    # provision_type above is the source's own label whenever the cited provision exists there;
    # the model's label is only a claim, and a mismatch is recorded in verification_issues.
    quote_verified: bool = False  # quote appears in the source
    provision_verified: bool = False  # ...and in the provision the model cited
    verification_issues: list[str] = Field(default_factory=list)
    included: bool = True  # human reviewer can exclude a rule

    @property
    def grounded(self) -> bool:
        """Quote, provision and R/G label all match the source."""
        return self.quote_verified and self.provision_verified and not self.verification_issues


class ProvisionGap(BaseModel):
    """A provision (or sub-paragraph) of the source that no verified rule cites. Found by code."""

    reference: str  # "BCOBS 2.3.1AR(3)"
    text: str
    model_reason: Optional[str] = None  # None: the model skipped it without saying so
    reviewed: bool = False  # a person has confirmed that no rule is needed


class RuleSet(BaseModel):
    """Rules extracted from one source, tagged with everything that produced them."""

    source_sha256: str = Field(min_length=64, max_length=64)
    prompt_version: str
    model_name: str
    schema_version: str = SCHEMA_VERSION
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    rules: list[Rule] = Field(min_length=1)
    gaps: list[ProvisionGap] = Field(default_factory=list)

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

    @property
    def excluded_rules(self) -> list[Rule]:
        """Not evaluated, by the reviewer's choice. Any at all makes a check a partial assessment."""
        return [r for r in self.rules if not r.included]

    @property
    def unreviewed_gaps(self) -> list[str]:
        return [g.reference for g in self.gaps if not g.reviewed]

    @property
    def selection_key(self) -> str:
        """Identifies the exact rules a check would use.

        ``cache_key`` covers how rules were produced, not which ones the reviewer ticked, so a
        report must be tied to this key to notice a changed selection or a re-extraction.
        """
        content = "".join(r.model_dump_json() for r in self.included_rules)
        return hashlib.sha256(f"{self.cache_key}|{content}".encode("utf-8")).hexdigest()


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
    note: str = Field(min_length=1)
    # "partly": the copy promotes several products and the source covers only some of them.
    source_covers_product: Literal["yes", "partly", "no", "unclear"]


class LLMFinding(_LLMModel):
    """Field order matters: the model writes evidence and reasoning before it commits to a status."""

    rule_id: str
    marketing_evidence: list[str] = Field(
        default_factory=list, description="Verbatim quotes from the marketing copy"
    )
    reasoning: str = Field(min_length=1)
    missing_information: Optional[str] = None
    status: LLMStatus


class EvaluationOutput(_LLMModel):
    scope_assessment: ScopeAssessment
    findings: list[LLMFinding]


class EvidenceCheck(BaseModel):
    quote: str
    verified: bool
    issue: Optional[str] = None  # why the quote was not accepted, e.g. "was not found in the ad"


class Finding(BaseModel):
    """A finding after code-side checks. One per evaluated rule."""

    rule_id: str
    status: FindingStatus
    evidence: list[EvidenceCheck] = Field(default_factory=list)
    reasoning: str
    missing_information: Optional[str] = None
    # Set by code on a "not applicable" that a person has to confirm (regcheck.applicability).
    applicability_issue: Optional[str] = None


OverallOutcome = Literal[
    "out_of_scope",
    "concerns_identified",
    "incomplete",
    "scope_unclear",
    "needs_review",
    "no_concerns_identified",
]


class OverallAssessment(BaseModel):
    """Set by code (``regcheck.assess``), never by the model."""

    outcome: OverallOutcome
    reasons: list[str] = Field(default_factory=list)


class Report(BaseModel):
    rule_set_key: str
    selection_key: str
    prompt_version: str
    ad_sha256: str
    model_name: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    scope_assessment: Optional[ScopeAssessment]
    overall: OverallAssessment
    findings: list[Finding]
    # Kept apart on purpose: a technical failure says nothing about the copy.
    execution_issues: list[str] = Field(
        default_factory=list,
        description="The run did not work as intended (missing/duplicate/unknown rule IDs)",
    )
    grounding_issues: list[str] = Field(
        default_factory=list,
        description="A rule or evidence quote could not be matched to its original text",
    )

    @property
    def regulatory_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.status != "evaluation_failed"]

    @property
    def failed_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "evaluation_failed"]
