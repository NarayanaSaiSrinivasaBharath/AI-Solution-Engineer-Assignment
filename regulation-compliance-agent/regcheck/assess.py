"""Derive the overall assessment from the scope, the findings and the checks.

Decided by code, not the model, so the rule "never reassure when it isn't justified" is
explicit and testable. The only positive outcome needs every condition to hold.
"""

from __future__ import annotations

from typing import Optional

from regcheck.models import Finding, OverallAssessment, ScopeAssessment


def assess_overall(
    scope: Optional[ScopeAssessment],
    findings: list[Finding],
    *,
    execution_issues: list[str],
    grounding_issues: list[str],
    ungrounded_rule_ids: list[str],
    excluded_rule_ids: list[str],
) -> OverallAssessment:
    # A rule that could not be matched to the regulation must not decide the result either way.
    statuses = [f.status for f in findings if f.rule_id not in ungrounded_rule_ids]
    discounted = [
        f.rule_id
        for f in findings
        if f.rule_id in ungrounded_rule_ids and f.status == "potential_concern"
    ]
    concerns = statuses.count("potential_concern")
    failed = [f.status for f in findings].count("evaluation_failed")  # technical: count them all
    missing = statuses.count("insufficient_evidence")
    covers = scope.source_covers_product if scope else "unclear"

    # Everything that stops a reassuring result. Shown whatever the outcome is.
    reasons: list[str] = []
    if covers == "no":
        reasons.append(
            "The regulatory source does not cover the advertised product, so these findings "
            "cannot show whether the copy is compliant. Check it against the rules that apply."
        )
    elif covers == "unclear":
        reasons.append("It is unclear whether the regulatory source covers the advertised product.")
    if concerns:
        reasons.append(f"{concerns} rule(s) raised a potential concern.")
    if discounted:
        reasons.append(
            f"Concerns not counted, because the rule failed source verification: {', '.join(discounted)}."
        )
    if missing:
        reasons.append(f"{missing} rule(s) could not be judged from the copy alone.")
    if not any(s in ("potential_concern", "no_concern_identified") for s in statuses):
        reasons.append("No rule could be applied and judged for this copy.")
    if grounding_issues:
        reasons.append("Some rules or evidence quotes failed verification.")
    if excluded_rule_ids:
        reasons.append(f"Rules excluded by the reviewer: {', '.join(excluded_rule_ids)}.")
    if failed:
        reasons.append(f"{failed} rule(s) were not evaluated because of a technical failure.")

    if covers == "no":
        outcome = "out_of_scope"
    elif concerns:
        outcome = "concerns_identified"
    elif failed:
        outcome = "incomplete"
    elif covers == "unclear":
        outcome = "scope_unclear"
    elif reasons or execution_issues:
        outcome = "needs_review"
    else:
        outcome = "no_concerns_identified"
    return OverallAssessment(outcome=outcome, reasons=reasons)
