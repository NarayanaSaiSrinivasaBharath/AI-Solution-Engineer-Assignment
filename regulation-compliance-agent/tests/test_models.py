"""Checks on the data contracts. These test shape rules, not legal correctness."""

import pytest
from pydantic import ValidationError

from regcheck.models import (
    SCHEMA_VERSION,
    ExtractedRule,
    LLMFinding,
    Rule,
    RuleSet,
    make_cache_key,
)

SHA = "a" * 64

RULE_FIELDS = dict(
    provision_id="BCOBS 2.3.1AR(1)",
    provision_type="R",
    source_quote="includes the name of the provider;",
    requirement="Name the provider.",
    test_question="Does the copy name the provider?",
    applies_when="Any payment service promotion.",
)


def make_rule(rule_id="R01", **overrides):
    return Rule(rule_id=rule_id, **{**RULE_FIELDS, **overrides})


def test_valid_extracted_rule():
    rule = ExtractedRule(**RULE_FIELDS)
    assert rule.provision_type == "R"
    assert rule.evidence_needed is None


def test_provision_type_must_be_r_or_g():
    with pytest.raises(ValidationError):
        ExtractedRule(**{**RULE_FIELDS, "provision_type": "X"})


def test_empty_source_quote_rejected():
    with pytest.raises(ValidationError):
        ExtractedRule(**{**RULE_FIELDS, "source_quote": "   "})


def test_model_cannot_add_extra_fields():
    # e.g. the model trying to set quote_verified itself
    with pytest.raises(ValidationError):
        ExtractedRule(**RULE_FIELDS, quote_verified=True)


def test_rule_id_format_enforced():
    with pytest.raises(ValidationError):
        make_rule(rule_id="rule-1")


def test_ruleset_rejects_duplicate_ids():
    with pytest.raises(ValidationError, match="duplicate"):
        RuleSet(
            source_sha256=SHA,
            prompt_version="1",
            model_name="m",
            rules=[make_rule("R01"), make_rule("R01")],
        )


def test_included_rules_respects_human_selection():
    rs = RuleSet(
        source_sha256=SHA,
        prompt_version="1",
        model_name="m",
        rules=[make_rule("R01"), make_rule("R02", included=False)],
    )
    assert [r.rule_id for r in rs.included_rules] == ["R01"]


@pytest.mark.parametrize(
    "changed",
    [
        dict(source_sha256="b" * 64),
        dict(prompt_version="2"),
        dict(model_name="other-model"),
        dict(schema_version="99"),
    ],
)
def test_cache_key_changes_when_any_input_changes(changed):
    base = dict(source_sha256=SHA, prompt_version="1", model_name="m", schema_version=SCHEMA_VERSION)
    assert make_cache_key(**base) != make_cache_key(**{**base, **changed})


def test_model_cannot_choose_evaluation_failed():
    # evaluation_failed is reserved for code (coverage check), not the model
    with pytest.raises(ValidationError):
        LLMFinding(rule_id="R01", status="evaluation_failed", reasoning="x")
