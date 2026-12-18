"""Derive the overall assessment from the scope, the findings and the checks.

Decided by code, not the model, so the rule "never reassure when it isn't justified" is
explicit and testable. The only positive outcome needs every condition to hold.
"""

from __future__ import annotations

from typing import Optional

from regcheck.models import Finding, OverallAssessment, OverallOutcome, Report, ScopeAssessment


def assess_overall(
    scope: Optional[ScopeAssessment],
    findings: list[Finding],
    *,
    execution_issues: list[str],
    grounding_issues: list[str],
    ungrounded_rule_ids: list[str],
    excluded_rule_ids: list[str],
    unreviewed_provisions: list[str],
) -> OverallAssessment:
    # A rule that could not be matched to the regulation must not decide the result either way.
    statuses = [f.status for f in findings if f.rule_id not in ungrounded_rule_ids]
    discounted = [
        f.rule_id
        for f in findings
        if f.rule_id in ungrounded_rule_ids and f.status == "potential_concern"
    ]
    concerns = statuses.count("potential_concern")
    failed = [f.status for f in findings].count("evaluation_failed")  # whatever the rule: count them all
    missing = statuses.count("insufficient_evidence")
    unresolved = [f.rule_id for f in findings if f.applicability_issue]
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
    elif covers == "partly":
        reasons.append(
            "The regulatory source covers only part of what the copy promotes. Check the rest "
            "against the rules that apply to it."
        )
    if concerns:
        reasons.append(f"{concerns} rule(s) raised a potential concern.")
    if discounted:
        reasons.append(
            f"Concerns not counted, because the rule failed source verification: {', '.join(discounted)}."
        )
    if missing:
        reasons.append(
            f"{missing} rule(s) could not be judged from the copy alone, for example because a factual "
            "claim needs outside proof. Each finding says what is missing."
        )
    if unresolved:
        reasons.append(
            f"{len(unresolved)} rule(s) were marked not applicable but may apply, so a person needs to "
            f"decide: {', '.join(unresolved)}."
        )
    if not any(s in ("potential_concern", "no_concern_identified") for s in statuses):
        reasons.append("No rule could be applied and judged for this copy.")
    if grounding_issues:
        reasons.append("Some rules or evidence quotes failed verification. They are listed with the results.")
    if excluded_rule_ids:
        reasons.append(
            f"Partial assessment: the reviewer excluded {len(excluded_rule_ids)} rule(s), which were not "
            f"evaluated: {', '.join(excluded_rule_ids)}."
        )
    if unreviewed_provisions:
        reasons.append(
            f"{len(unreviewed_provisions)} provision(s) of the source gave no rule and have not been "
            "reviewed. See the Rules page."
        )
    if failed:
        reasons.append(
            f"{failed} rule(s) have no usable finding: it was missing, contradictory or not "
            "supported by the copy."
        )

    if execution_issues and not failed:  # with a failed rule, the line above already explains it
        reasons.append("The model's reply had technical problems. They are listed with the results.")

    if covers == "no":
        outcome = "out_of_scope"
    elif concerns:
        outcome = "concerns_identified"
    elif failed:
        outcome = "incomplete"
    elif covers in ("unclear", "partly"):
        outcome = "scope_unclear"
    elif reasons:
        outcome = "needs_review"
    else:
        outcome = "no_concerns_identified"
    return OverallAssessment(outcome=outcome, reasons=reasons)


# Fixed wording, so the advice is as predictable as the outcome. It suggests; the reviewer decides.
NEXT_STEP: dict[OverallOutcome, str] = {
    "out_of_scope": (
        "Do not rely on this check. Find out which rules apply to this product, and have the copy "
        "reviewed against those."
    ),
    "concerns_identified": (
        "Hold this version of the copy. Review each concern below, change the copy or record why "
        "it is acceptable, then run the check again."
    ),
    "incomplete": "Run the check again. Some rules have no usable finding, so this result is not complete.",
    "scope_unclear": "Confirm what is advertised and which parts these FCA rules apply to, before using the findings.",
    "needs_review": "Have a compliance reviewer settle the points listed above before the copy is used.",
    "no_concerns_identified": "Continue to your normal compliance approval. This check does not replace it.",
}


def next_steps(report: Report) -> list[str]:
    """What the reviewer could do next. The outcome shows one problem; a second may need action too."""
    outcome = report.overall.outcome
    steps = [NEXT_STEP[outcome]]
    if outcome == "concerns_identified":
        scope = report.scope_assessment
        if scope is None or scope.source_covers_product in ("unclear", "partly"):
            steps.append("Also confirm whether these FCA rules apply to everything the copy advertises.")
        if report.failed_findings:
            steps.append("Some rules have no usable finding, so there may be more concerns than shown.")
    return steps
