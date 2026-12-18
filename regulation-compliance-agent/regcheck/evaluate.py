"""Stage B: check marketing copy against a RuleSet.

ad text + included rules -> LLM (EvaluationOutput) -> code checks -> Report

The code checks are the point of this module (decisions 4, 10, 16):
* coverage: every included rule gets exactly one finding. Missing ones are requested once more.
  One still missing, or two that contradict each other, becomes ``evaluation_failed``.
* evidence: every quoted passage must be meaningful and appear in the ad. "No concern" needs
  such a quote, and a concern may rest on something missing, but not on rejected quotes only.
  Otherwise the finding becomes ``evaluation_failed``. Rejected quotes stay visible.
* contradiction: a "no concern" whose own text says otherwise becomes ``evaluation_failed``.
* applicability: a "not applicable" that does not fit the source, the copy or its own reasoning
  keeps its status but needs a person, so it blocks a reassuring result.
* overall: ``regcheck.assess`` combines scope, findings and checks into one outcome.

Problems running the check (``execution_issues``) are kept apart from problems matching a
quote to its text (``grounding_issues``), and both are separate from the findings.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Optional

from regcheck.applicability import unresolved_applicability
from regcheck.assess import assess_overall
from regcheck.extract import SOURCE_SCOPE, sha256_text
from regcheck.llm import LLMClient, LLMError
from regcheck.models import (
    EvaluationOutput,
    EvidenceCheck,
    Finding,
    LLMFinding,
    OverallAssessment,
    Report,
    Rule,
    RuleSet,
    ScopeAssessment,
)
from regcheck.prompts import Prompt, load_prompt
from regcheck.validation import MAX_AD_CHARS, InputError, validate_text
from regcheck.verify import evidence_issue

DEFAULT_PROMPT = "evaluation_v3"

logger = logging.getLogger(__name__)

SYSTEM = "You are a careful compliance reviewer. Follow the output schema exactly."


def _rules_for_prompt(rules: list[Rule]) -> str:
    """Only what the model needs to judge a rule. No source quote, no verification flags."""
    return json.dumps(
        [
            {
                "rule_id": r.rule_id,
                "provision": r.provision_id,
                "provision_type": r.provision_type,
                "requirement": r.requirement,
                "test_question": r.test_question,
                "applies_when": r.applies_when,
                "evidence_needed": r.evidence_needed,
            }
            for r in rules
        ],
        indent=2,
    )


def _ask(client: LLMClient, prompt: Prompt, rules: list[Rule], ad_text: str) -> EvaluationOutput:
    user = prompt.render(
        source_scope=SOURCE_SCOPE, rules_json=_rules_for_prompt(rules), ad_text=ad_text
    )
    return client.generate(system=SYSTEM, user=user, schema=EvaluationOutput)


# Plain statements that a rule is not met. Deliberately narrow: it catches an outright
# contradiction, not a subtle one.
_ADVERSE = re.compile(
    r"\b(?:breach(?:es)?|violates?|contravenes?|conflicts? with|fails? to (?:meet|comply)"
    r"|does not (?:meet|comply)|(?:is|are|appears|seems)(?: \w+)? misleading)\b"
)
_HEDGE = re.compile(
    r"\b(?:not|no|nothing|never|without|none|nor|neither|avoids?|if|unless|whether|would|could|cannot)\b|n't"
)


# Ways of saying that nothing is missing. The whole text has to match, so "None of the fees are
# given" still counts as missing information.
_NOTHING_MISSING = re.compile(
    r"(?:none|null|nil|nothing|n/?a|not applicable|not (?:needed|required)"
    r"|(?:none|nothing|no)(?: (?:further|additional|more|other|extra|missing|else))*(?: information)?"
    r"(?: (?:is|was))?(?: (?:needed|required|missing|necessary))?)?"
)


def _contradiction(raw: LLMFinding) -> Optional[str]:
    """Why a "no concern" or "not applicable" does not fit its own text, or None.

    A concern is never downgraded here.
    """
    if raw.status not in ("no_concern_identified", "not_applicable"):
        return None
    label = "no concern" if raw.status == "no_concern_identified" else "not applicable"
    missing = " ".join((raw.missing_information or "").lower().split()).strip(" .-")
    if not _NOTHING_MISSING.fullmatch(missing):
        return f"answered {label} but listed information it still needed"
    for sentence in re.split(r"[.;!?]\s", raw.reasoning.lower()):
        if _ADVERSE.search(sentence) and not _HEDGE.search(_ADVERSE.sub("", sentence)):
            return f"answered {label} but its reasoning describes a problem"
    return None


# "This rule does not apply here." only repeats the status. "No overdraft is mentioned." is a reason.
_ONLY_REPEATS_NOT_APPLICABLE = re.compile(
    r"(?:(?:this|the|it|rule|guidance|provision|is|was)\s+)*"
    r"(?:n/?a|not applicable|not relevant|irrelevant|(?:does not|doesn't|do not) (?:apply|concern))"
    r"(?:\s+(?:here|to|for|in|this|the|marketing|copy|ad|advert|case|text))*"
)


def _checked_finding(raw: LLMFinding, ad_text: str) -> tuple[Finding, list[str], list[str]]:
    """Turn the model's finding into ours. Returns (finding, execution issues, grounding issues)."""
    rule_id, label = raw.rule_id, raw.status.replace("_", " ")
    positive = raw.status == "no_concern_identified"
    concern = raw.status == "potential_concern"
    evidence = []
    for quote in raw.marketing_evidence:
        # A reassuring status has to point at a phrase. "guaranteed" alone can support a concern.
        issue = evidence_issue(quote, ad_text, min_words=2 if positive else 1)
        evidence.append(EvidenceCheck(quote=quote, verified=issue is None, issue=issue))
    grounding = [f"{rule_id}: the evidence quote “{e.quote}” {e.issue}" for e in evidence if e.issue]
    usable = any(e.verified for e in evidence)

    problem = None
    if concern and not evidence:
        # Legitimate for an omission, such as a missing firm name: there is nothing to quote.
        grounding.append(f"{rule_id}: the concern has no quote, so code could not check it against the copy")
    elif (positive or concern) and not usable:
        problem = f"{label} has no verified quote from the copy"
        grounding.append(f"{rule_id}: {problem}")
    elif positive and grounding:
        problem = f"{label} relies partly on a rejected quote"
    contradiction = _contradiction(raw) if positive else None
    execution = [f"{rule_id}: the model {contradiction}"] if contradiction else []

    finding = Finding(
        rule_id=rule_id,
        status=raw.status,
        evidence=evidence,
        reasoning=raw.reasoning,
        missing_information=raw.missing_information,
    )
    if raw.status == "not_applicable":
        if doubt := _contradiction(raw):
            finding.applicability_issue = f"the model {doubt}"
        elif _ONLY_REPEATS_NOT_APPLICABLE.fullmatch(" ".join(raw.reasoning.lower().split()).strip(" .")):
            finding.applicability_issue = "the model did not explain why the rule does not apply"
    if problem or contradiction:
        why = " and ".join(filter(None, (contradiction and f"the model {contradiction}", problem)))
        finding.status = "evaluation_failed"
        finding.reasoning = f"Not accepted: {why}. The model answered “{label}”, reasoning: {raw.reasoning}"
    return finding, execution, grounding


def _merge_scope(first: ScopeAssessment, second: ScopeAssessment) -> ScopeAssessment:
    """Two replies about the same ad. If they disagree on scope, neither is relied on."""
    a, b = first.source_covers_product, second.source_covers_product
    if a == b:
        return first
    note = f"The model gave two different answers on scope ({a}, then {b}), so it is treated as unclear. {first.note}"
    return first.model_copy(update={"source_covers_product": "unclear", "note": note})


def overall_for(
    rule_set: RuleSet,
    scope: Optional[ScopeAssessment],
    findings: list[Finding],
    execution_issues: list[str],
    grounding_issues: list[str],
) -> OverallAssessment:
    """The overall result for these findings, given the reviewer's current choices on the rules."""
    return assess_overall(
        scope,
        findings,
        execution_issues=execution_issues,
        grounding_issues=grounding_issues,
        ungrounded_rule_ids=[r.rule_id for r in rule_set.included_rules if not r.grounded],
        excluded_rule_ids=[r.rule_id for r in rule_set.excluded_rules],
        unreviewed_provisions=rule_set.unreviewed_gaps,
    )


def evaluate_ad(
    client: LLMClient, rule_set: RuleSet, ad_text: str, prompt: Prompt | None = None
) -> Report:
    validate_text(ad_text, label="marketing copy", max_chars=MAX_AD_CHARS)
    expected = [r.rule_id for r in rule_set.included_rules]
    if not expected:
        raise InputError("No rules are selected. Tick at least one rule before running a check.")

    prompt = prompt or load_prompt(DEFAULT_PROMPT)
    output = _ask(client, prompt, rule_set.included_rules, ad_text)

    returned: dict[str, list[LLMFinding]] = {}
    for raw in output.findings:
        returned.setdefault(raw.rule_id, []).append(raw)

    execution_issues: list[str] = []
    grounding_issues: list[str] = []
    scope = output.scope_assessment

    # In live runs the model sometimes ended its list early. Ask once more, for those rules only.
    missing = [r for r in rule_set.included_rules if r.rule_id not in returned]
    if missing:
        logger.warning("findings missing for %d of %d rules; asking again", len(missing), len(expected))
        missing_ids = {r.rule_id for r in missing}
        try:
            second = _ask(client, prompt, missing, ad_text)
            merged = _merge_scope(scope, second.scope_assessment)
            if merged is not scope:
                execution_issues.append("The model's two replies disagreed on scope; treated as unclear")
                scope = merged
            for raw in second.findings:
                if raw.rule_id in missing_ids:
                    returned.setdefault(raw.rule_id, []).append(raw)
        except LLMError as exc:
            execution_issues.append(f"Second request for the missing findings failed: {exc}")

    unknown = sorted(set(returned) - set(expected))
    if unknown:
        execution_issues.append(f"Findings for unknown rule IDs were ignored: {unknown}")

    findings: list[Finding] = []
    for rule_id in expected:
        raws = returned.get(rule_id, [])
        statuses = sorted({raw.status for raw in raws})
        if len(statuses) != 1:
            problem = (
                f"returned conflicting findings ({', '.join(statuses)})"
                if raws
                else "returned no finding"
            )
            execution_issues.append(f"{rule_id}: the model {problem}")
            findings.append(
                Finding(
                    rule_id=rule_id,
                    status="evaluation_failed",
                    reasoning=f"The model {problem} for this rule. Re-run the check.",
                )
            )
            continue
        if len(raws) > 1:
            execution_issues.append(f"{rule_id}: duplicate findings returned (first one kept)")

        finding, execution, grounding = _checked_finding(raws[0], ad_text)
        findings.append(finding)
        execution_issues += execution
        grounding_issues += grounding

    if scope.source_covers_product == "no":  # then "not applicable" is the expected answer
        for finding in findings:
            finding.applicability_issue = None
    else:
        doubts = unresolved_applicability(findings, rule_set.included_rules, ad_text)
        for finding in findings:
            finding.applicability_issue = finding.applicability_issue or doubts.get(finding.rule_id)

    ungrounded = [r.rule_id for r in rule_set.included_rules if not r.grounded]
    if ungrounded:
        grounding_issues.append(
            f"Rules that failed source verification, not counted in the overall result: {ungrounded}"
        )

    return Report(
        rule_set_key=rule_set.cache_key,
        selection_key=rule_set.selection_key,
        prompt_version=prompt.version,
        ad_sha256=sha256_text(ad_text),
        model_name=client.model_name,
        scope_assessment=scope,
        overall=overall_for(rule_set, scope, findings, execution_issues, grounding_issues),
        findings=findings,
        execution_issues=execution_issues,
        grounding_issues=grounding_issues,
    )
