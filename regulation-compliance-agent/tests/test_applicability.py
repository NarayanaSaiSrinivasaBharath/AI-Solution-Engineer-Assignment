""""Not applicable" needs no evidence, so it must not be a silent way to a reassuring result."""

import pytest

from regcheck.evaluate import evaluate_ad
from regcheck.extract import load_source, sha256_text
from regcheck.llm import FakeLLM
from regcheck.models import Rule, RuleSet

AD = "Tern Transfers Ltd sends money to 40 countries. Our fee is £2 and most transfers take one day."
# Core rules, a banking/payments pair, and rules that only matter for certain wording.
PROVISIONS = {
    "R01": "BCOBS 2.2.1R",
    "R02": "BCOBS 2.2.5G(1)",
    "R03": "BCOBS 2.2.5G(2)",
    "R04": "BCOBS 2.2.6G",
    "R05": "BCOBS 2.3.1R(1)",
    "R06": "BCOBS 2.3.1R(2)",
    "R07": "BCOBS 2.3.1AR(1)",
    "R08": "BCOBS 2.3.1AR(2)",
    "R09": "BCOBS 2.3.5G",
    "R10": "BCOBS 2.3.7R",
    "R11": "BCOBS 2.3.7AG",
    "R12": "BCOBS 2.3.8R(1)",
}
# What a careful model answers for AD: a payment service, with none of the special wording.
NOT_APPLICABLE = {"R02", "R03", "R04", "R05", "R06", "R10", "R11", "R12"}


def _rule_set():
    rules = [
        Rule(
            rule_id=rule_id,
            provision_id=provision,
            provision_type="R",
            source_quote="q",
            requirement="r",
            test_question="t",
            applies_when="a",
            quote_verified=True,
            provision_verified=True,
        )
        for rule_id, provision in PROVISIONS.items()
    ]
    return RuleSet(source_sha256=sha256_text(load_source()), prompt_version="p", model_name="m", rules=rules)


def _run(not_applicable=NOT_APPLICABLE, ad=AD, covers="yes", changes=None):
    findings = [
        {
            "rule_id": rule_id,
            "marketing_evidence": [] if rule_id in not_applicable else [" ".join(ad.split()[:3])],
            "reasoning": "The copy does not mention this." if rule_id in not_applicable else "Consistent with the rule.",
            "missing_information": None,
            "status": "not_applicable" if rule_id in not_applicable else "no_concern_identified",
            **(changes or {}).get(rule_id, {}),
        }
        for rule_id in PROVISIONS
    ]
    scope = {"product_type": "p", "note": "n", "source_covers_product": covers}
    return evaluate_ad(FakeLLM({"EvaluationOutput": {"scope_assessment": scope, "findings": findings}}), _rule_set(), ad)


def _flagged(report):
    return {f.rule_id for f in report.findings if f.applicability_issue}


def test_reasonable_not_applicable_answers_are_accepted():
    report = _run()
    assert _flagged(report) == set()
    assert report.overall.outcome == "no_concerns_identified"


@pytest.mark.parametrize("rule_id", ["R01", "R07", "R08", "R09"])
def test_core_rule_marked_not_applicable_needs_a_person(rule_id):
    # Previously green, even for "fair, clear and not misleading" itself.
    report = _run(NOT_APPLICABLE | {rule_id})
    assert rule_id in _flagged(report)
    assert report.overall.outcome == "needs_review"
    assert any("may apply" in r and rule_id in r for r in report.overall.reasons)
    finding = next(f for f in report.findings if f.rule_id == rule_id)
    assert finding.status == "not_applicable"  # the model's answer is kept, not replaced


def test_almost_everything_not_applicable_is_not_reassuring():
    report = _run(set(PROVISIONS) - {"R01"})  # previously green on one "no concern"
    assert {"R05", "R06", "R07", "R08", "R09"} <= _flagged(report)
    assert report.overall.outcome == "needs_review"


def test_banking_rules_can_stand_in_for_payment_rules():
    report = _run({"R02", "R03", "R04", "R07", "R08", "R10", "R11", "R12"})
    assert _flagged(report) == set() and report.overall.outcome == "no_concerns_identified"


@pytest.mark.parametrize(
    "changes",
    [
        {"reasoning": "The copy is misleading and breaches this rule."},
        {"missing_information": "Whether the account has an overdraft."},
    ],
)
def test_not_applicable_that_contradicts_itself_needs_a_person(changes):
    report = _run(changes={"R04": changes})
    assert _flagged(report) == {"R04"} and report.overall.outcome == "needs_review"


@pytest.mark.parametrize(
    "wording, expected",
    [
        ("Your money is 100% secure.", {"R02", "R03"}),
        ("Rates are guaranteed.", {"R02", "R03"}),
        ("Use your overdraft abroad.", {"R04"}),
        ("The best rates around.", {"R10", "R11"}),
        ("Earn 4% AER on your balance.", {"R12"}),
        ("Interested? Get in touch.", set()),
    ],
)
def test_wording_that_triggers_a_rule_is_compared_with_the_answer(wording, expected):
    report = _run(ad=f"{AD} {wording}")
    assert _flagged(report) == expected
    assert (report.overall.outcome == "needs_review") == bool(expected)


def test_out_of_scope_copy_is_not_asked_about_applicability():
    report = _run(set(PROVISIONS), covers="no")
    assert _flagged(report) == set() and report.overall.outcome == "out_of_scope"


def test_doubtful_applicability_does_not_hide_a_concern():
    report = _run(NOT_APPLICABLE | {"R09"}, changes={"R01": {"status": "potential_concern"}})
    assert report.overall.outcome == "concerns_identified"
    assert any("may apply" in r for r in report.overall.reasons)


@pytest.mark.parametrize("reasoning", ["N/A", "Not applicable.", "This rule does not apply to this copy.", "Not relevant here."])
def test_not_applicable_without_a_reason_needs_a_person(reasoning):
    report = _run(changes={"R04": {"reasoning": reasoning}})
    assert _flagged(report) == {"R04"} and report.overall.outcome == "needs_review"


@pytest.mark.parametrize("reasoning", ["No overdraft is mentioned.", "Does not apply, because no overdraft is offered."])
def test_a_short_reason_is_still_a_reason(reasoning):
    assert _flagged(_run(changes={"R04": {"reasoning": reasoning}})) == set()
