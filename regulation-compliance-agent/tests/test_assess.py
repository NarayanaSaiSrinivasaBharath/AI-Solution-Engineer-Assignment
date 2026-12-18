"""Overall assessment: when may the app say nothing was found? (offline, no LLM)"""

from itertools import product

import pytest

from regcheck.assess import assess_overall
from regcheck.models import Finding, ScopeAssessment

STATUSES = (
    "potential_concern",
    "no_concern_identified",
    "insufficient_evidence",
    "not_applicable",
    "evaluation_failed",
)


def _assess(covers, *statuses, execution=(), grounding=(), ungrounded=(), excluded=(), unreviewed=()):
    scope = covers and ScopeAssessment(product_type="p", source_covers_product=covers, note="n")
    findings = [
        Finding(rule_id=f"R{i:02d}", status=s, reasoning="x") for i, s in enumerate(statuses, 1)
    ]
    return assess_overall(
        scope,
        findings,
        execution_issues=list(execution),
        grounding_issues=list(grounding),
        ungrounded_rule_ids=list(ungrounded),
        excluded_rule_ids=list(excluded),
        unreviewed_provisions=list(unreviewed),
    )


@pytest.mark.parametrize("statuses", product(STATUSES, repeat=2))
def test_out_of_scope_wins_over_every_combination_of_findings(statuses):
    assert _assess("no", *statuses).outcome == "out_of_scope"


@pytest.mark.parametrize("covers", ["no", "partly", "unclear", None])
def test_reassuring_outcome_requires_confirmed_scope(covers):
    result = _assess(covers, "no_concern_identified", "not_applicable")
    assert result.outcome != "no_concerns_identified" and result.reasons


def test_reassuring_outcome_when_every_condition_holds():
    result = _assess("yes", "no_concern_identified", "not_applicable")
    assert result.outcome == "no_concerns_identified" and result.reasons == []


@pytest.mark.parametrize(
    "statuses, problems, outcome",
    [
        (["potential_concern", "no_concern_identified"], {}, "concerns_identified"),
        (["evaluation_failed", "no_concern_identified"], {}, "incomplete"),
        (["insufficient_evidence", "no_concern_identified"], {}, "needs_review"),
        (["not_applicable"], {}, "needs_review"),  # nothing was actually tested
        (["no_concern_identified"], {"grounding": ["x"]}, "needs_review"),
        (["no_concern_identified"], {"execution": ["x"]}, "needs_review"),
        (["no_concern_identified"], {"excluded": ["R02"]}, "needs_review"),
        (["no_concern_identified"], {"unreviewed": ["BCOBS 2.2.6G"]}, "needs_review"),
    ],
)
def test_anything_short_of_a_clean_run_is_not_reassuring(statuses, problems, outcome):
    assert _assess("yes", *statuses, **problems).outcome == outcome


def test_technical_failure_does_not_count_as_a_concern_or_hide_one():
    result = _assess("yes", "evaluation_failed", "potential_concern")
    assert result.outcome == "concerns_identified"
    assert "1 rule(s) raised a potential concern." in result.reasons
    assert any("no usable finding" in r for r in result.reasons)


def test_concern_from_an_unverified_rule_does_not_decide_the_result():
    # Previously a concern resting only on an invented provision produced the headline result.
    result = _assess(
        "yes", "potential_concern", "no_concern_identified", grounding=["x"], ungrounded=["R01"]
    )
    assert result.outcome == "needs_review"
    assert any("not counted" in r and "R01" in r for r in result.reasons)


def test_verified_concern_still_counts_beside_an_unverified_one():
    result = _assess(
        "yes", "potential_concern", "potential_concern", grounding=["x"], ungrounded=["R01"]
    )
    assert result.outcome == "concerns_identified"
    assert "1 rule(s) raised a potential concern." in result.reasons


def test_unverified_rule_alone_is_not_a_judgement():
    result = _assess("yes", "no_concern_identified", grounding=["x"], ungrounded=["R01"])
    assert "No rule could be applied and judged for this copy." in result.reasons


def test_failure_of_an_unverified_rule_is_still_a_technical_failure():
    result = _assess("yes", "evaluation_failed", grounding=["x"], ungrounded=["R01"])
    assert result.outcome == "incomplete"


def test_partly_covered_copy_is_inconclusive_even_without_concerns():
    # Previously a wallet plus a crypto fund could be scoped "yes" and end as "no concerns".
    result = _assess("partly", "no_concern_identified")
    assert result.outcome == "scope_unclear" and "only part" in result.reasons[0]


PROBLEMS = ("execution", "grounding", "excluded", "unreviewed")


@pytest.mark.parametrize("covers", ["yes", "partly", "no", "unclear", None])
@pytest.mark.parametrize("statuses", product(STATUSES, repeat=2))
def test_only_a_reassuring_result_comes_without_reasons(covers, statuses):
    for flags in product([False, True], repeat=len(PROBLEMS)):
        problems = {name: ["x"] for name, on in zip(PROBLEMS, flags) if on}
        result = _assess(covers, *statuses, **problems)
        assert bool(result.reasons) == (result.outcome != "no_concerns_identified")


@pytest.mark.parametrize("covers", ["yes", "partly", "no", "unclear"])
def test_excluded_rules_always_make_it_partial_and_never_reassuring(covers):
    result = _assess(covers, "no_concern_identified", excluded=["R02"])
    assert result.outcome != "no_concerns_identified"
    assert any(r.startswith("Partial assessment") and "R02" in r for r in result.reasons)
