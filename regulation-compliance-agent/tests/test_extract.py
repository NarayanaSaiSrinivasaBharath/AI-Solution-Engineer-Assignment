"""Stage A: extraction, ID assignment and quote verification (offline, FakeLLM)."""

import pytest

from regcheck.extract import extract_rules, load_source, sha256_text
from regcheck.llm import FakeLLM
from regcheck.prompts import load_prompt
from regcheck.validation import InputError
from regcheck.verify import normalise, quote_in_text

SOURCE = load_source()


def _rule(quote: str, pid: str = "BCOBS 2.2.1R") -> dict:
    return dict(
        provision_id=pid,
        provision_type="R",
        source_quote=quote,
        requirement="r",
        test_question="q?",
        applies_when="always",
        evidence_needed=None,
    )


def test_ids_assigned_by_code_and_sequential():
    client = FakeLLM({"ExtractionOutput": {"rules": [_rule("fair, clear and not misleading")] * 3}})
    ids = [r.rule_id for r in extract_rules(client, SOURCE).rules]
    assert ids == ["R01", "R02", "R03"]


def test_real_quote_verified_and_invented_quote_not():
    client = FakeLLM(
        {
            "ExtractionOutput": {
                "rules": [
                    _rule("must take reasonable steps to ensure that a communication"),
                    _rule("firms must always show a risk warning"),  # not in the source
                ]
            }
        }
    )
    rules = extract_rules(client, SOURCE).rules
    assert [r.quote_verified for r in rules] == [True, False]


def test_fixture_rules_all_pass_source_verification():
    assert all(r.grounded for r in extract_rules(FakeLLM.from_dir(), SOURCE).rules)


def test_source_type_replaces_a_wrong_model_label_and_is_flagged():
    quote = "should make clear that such sums constitute borrowing or credit."
    client = FakeLLM({"ExtractionOutput": {"rules": [_rule(quote, "BCOBS 2.2.6G")]}})  # says "R"
    rule = extract_rules(client, SOURCE).rules[0]
    assert rule.provision_type == "G"
    assert not rule.grounded and "the source marks it G" in rule.verification_issues[0]


def test_real_quote_under_the_wrong_provision_is_not_grounded():
    quote = "must take reasonable steps to ensure that a communication"
    client = FakeLLM({"ExtractionOutput": {"rules": [_rule(quote, "BCOBS 9.9.9R")]}})
    rule = extract_rules(client, SOURCE).rules[0]
    assert rule.quote_verified and not rule.provision_verified and not rule.grounded


def test_empty_source_is_rejected_before_any_llm_call():
    client = FakeLLM.from_dir()
    with pytest.raises(InputError, match="empty"):
        extract_rules(client, "  ")
    assert client.calls == []


def test_rule_set_is_tagged_for_cache_key():
    rule_set = extract_rules(FakeLLM.from_dir(), SOURCE)
    assert rule_set.source_sha256 == sha256_text(SOURCE)
    assert rule_set.prompt_version == "extraction_v4"
    assert rule_set.model_name == "fake-fixtures"


def test_prompt_renders_source_and_strips_comment():
    text = load_prompt("extraction_v4").render(source_text="SRC {braces}")
    assert "SRC {braces}" in text
    assert "<!--" not in text and "Prompt design notes" not in text


def test_quote_matching_ignores_whitespace_and_curly_quotes():
    assert quote_in_text("not   misleading\n", "It is not misleading.")
    assert quote_in_text('"guaranteed"', "described as “guaranteed”")
    assert not quote_in_text("", "anything")
    assert normalise("A  B") == "a b"


def _gaps(rules, skipped=()):
    client = FakeLLM({"ExtractionOutput": {"rules": rules, "skipped_provisions": list(skipped)}})
    return {g.reference: g for g in extract_rules(client, SOURCE).gaps}


def test_truncated_extraction_is_reported_instead_of_passing_silently():
    # Confirmed defect: one rule for the whole source raised no issue at all.
    gaps = _gaps([_rule("must take reasonable steps to ensure that a communication")])
    assert "BCOBS 2.2.1R" not in gaps
    assert "BCOBS 2.3.1AR(2)" in gaps and gaps["BCOBS 2.3.1AR(2)"].text.startswith("(2) is accurate")
    assert not any(g.reviewed for g in gaps.values())


def test_the_models_reason_is_shown_but_does_not_settle_a_gap():
    gaps = _gaps(
        [_rule("must take reasonable steps to ensure that a communication")],
        [{"provision_id": "BCOBS 2.2.2 G", "reason": "explains proportionality"},
         {"provision_id": "BCOBS 2.3.7CG", "reason": "a definition"}],
    )
    assert gaps["BCOBS 2.2.2G"].model_reason == "explains proportionality"
    assert gaps["BCOBS 2.3.7CG(3)"].model_reason == "a definition"
    assert gaps["BCOBS 2.2.6G"].model_reason is None  # skipped without saying so
    assert not gaps["BCOBS 2.2.2G"].reviewed


def test_a_rule_with_a_false_citation_covers_nothing():
    gaps = _gaps([_rule("an invented quote about overdraft wording", "BCOBS 2.2.6G")])
    assert "BCOBS 2.2.6G" in gaps


def test_claiming_to_skip_a_provision_that_has_a_rule_changes_nothing():
    gaps = _gaps(
        [_rule("must take reasonable steps to ensure that a communication")],
        [{"provision_id": "BCOBS 2.2.1R", "reason": "x"}],
    )
    assert "BCOBS 2.2.1R" not in gaps


RISKS = "does not emphasise any potential benefits of a payment service"


@pytest.mark.parametrize("label", ["-accuracy", " - risks", ": fair and balanced", " – risks"])
def test_label_added_to_a_citation_is_dropped(label):
    # Live runs returned "BCOBS 2.3.1AR(2)-risks". The quote was real, but the rule did not count.
    client = FakeLLM({"ExtractionOutput": {"rules": [_rule(RISKS, f"BCOBS 2.3.1AR(2){label}")]}})
    rule_set = extract_rules(client, SOURCE)
    assert rule_set.rules[0].provision_id == "BCOBS 2.3.1AR(2)" and rule_set.rules[0].grounded
    assert "BCOBS 2.3.1AR(2)" not in {g.reference for g in rule_set.gaps}


@pytest.mark.parametrize(
    "citation, quote",
    [
        ("BCOBS 2.3.1AR(3)-risks", RISKS),  # wrong paragraph
        ("BCOBS 2.3.1AR(9)-risks", RISKS),  # no such paragraph
        ("BCOBS 9.9.9R-risks", RISKS),  # no such provision
        ("BCOBS 2.3.1AR(2)-accuracy", "is accurate"),  # quote still too short
        ("BCOBS 2.3.1AR(2)-BCOBS 2.2.1R", RISKS),  # two citations, not a label
    ],
)
def test_dropping_a_label_does_not_relax_the_other_checks(citation, quote):
    client = FakeLLM({"ExtractionOutput": {"rules": [_rule(quote, citation)]}})
    assert not extract_rules(client, SOURCE).rules[0].grounded
