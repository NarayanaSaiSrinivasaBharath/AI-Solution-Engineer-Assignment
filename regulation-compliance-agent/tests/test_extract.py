"""Stage A: extraction, ID assignment and quote verification (offline, FakeLLM)."""

from regcheck.extract import extract_rules, load_source, sha256_text
from regcheck.llm import FakeLLM
from regcheck.prompts import load_prompt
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


def test_fixture_run_flags_quote_not_in_source():
    # The shipped fixture's 3rd rule quotes BCOBS 2.3, which is not in our 2.2 source.
    rule_set = extract_rules(FakeLLM.from_dir(), SOURCE)
    assert [r.quote_verified for r in rule_set.rules] == [True, True, False]


def test_rule_set_is_tagged_for_cache_key():
    rule_set = extract_rules(FakeLLM.from_dir(), SOURCE)
    assert rule_set.source_sha256 == sha256_text(SOURCE)
    assert rule_set.prompt_version == "extraction_v1"
    assert rule_set.model_name == "fake-fixtures"


def test_prompt_renders_source_and_strips_comment():
    text = load_prompt("extraction_v1").render(source_text="SRC {braces}")
    assert "SRC {braces}" in text
    assert "<!--" not in text and "Prompt design notes" not in text


def test_quote_matching_ignores_whitespace_and_curly_quotes():
    assert quote_in_text("not   misleading\n", "It is not misleading.")
    assert quote_in_text('"guaranteed"', "described as “guaranteed”")
    assert not quote_in_text("", "anything")
    assert normalise("A  B") == "a b"
