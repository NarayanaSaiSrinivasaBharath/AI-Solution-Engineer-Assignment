"""Citation checks: quote, provision and R/G label against the real source (offline)."""

import re

import pytest

from regcheck.extract import load_source
from regcheck.verify import (
    check_citation,
    evidence_issue,
    find_quote,
    parse_provisions,
    quote_in_text,
    uncovered_provisions,
)

SOURCE = load_source()
FAIR = "must take reasonable steps to ensure that a communication"
OVERDRAFT = "should make clear that such sums constitute borrowing or credit."
PARA_1 = "that term is capable of being a fair, clear and not misleading description of it"
PARA_2 = "the firm or other provider communicates all of the information necessary"
STEM = "should not describe a feature of a product or service"
RISKS = "does not emphasise any potential benefits of a payment service or electronic money product"
TAIL = "is either included in that communication or financial promotion"
RATE = "is likely to be misleading if it presents an exchange rate"


def test_every_provision_is_parsed_with_its_type():
    types = {p.provision_id: p.provision_type for p in parse_provisions(SOURCE).values()}
    assert types == {
        "BCOBS 2.2.1": "R",
        **{f"BCOBS 2.2.{n}": "G" for n in ("2", "3", "4", "5", "5A", "5B", "6", "7")},
        **{f"BCOBS 2.3.{n}": "R" for n in ("1", "1A", "7", "7B", "8", "10")},
        **{f"BCOBS 2.3.{n}": "G" for n in ("2", "3", "4", "5", "6", "7A", "7C", "11")},
    }


@pytest.mark.parametrize(
    "quote, citation, kind",
    [
        (FAIR, "BCOBS 2.2.1R", "R"),
        (FAIR, "BCOBS 2.2.1 R", "R"),  # both spellings seen from the live model
        (FAIR, "2.2.1", "R"),
        (RATE, "BCOBS 2.2.5AG", "G"),
        (RATE, "BCOBS 2.2.5A G", "G"),
        (PARA_1, "BCOBS 2.2.5G(1)", "G"),
        (PARA_2, "BCOBS 2.2.5 G (2)", "G"),
        (RISKS, "BCOBS 2.3.1AR(2)", "R"),
        (TAIL, "BCOBS 2.3.8R(1)", "R"),  # closing words also support either paragraph
        (STEM, "BCOBS 2.2.5G(2)", "G"),  # shared opening words support either paragraph
    ],
)
def test_correct_citations_pass(quote, citation, kind):
    check = check_citation(quote, citation, kind, SOURCE)
    assert check.issues == [] and check.quote_verified and check.provision_verified
    assert check.source_type == kind


@pytest.mark.parametrize(
    "quote, citation, kind, message",
    [
        (FAIR, "BCOBS 9.9.9R", "R", "does not exist"),
        (FAIR, "COBS 2.2.1R", "R", "does not exist"),  # right number, wrong sourcebook
        (FAIR, "the fair rule", "R", "does not exist"),
        (FAIR, "BCOBS 2.2.6G", "G", "it is in BCOBS 2.2.1"),
        (PARA_1, "BCOBS 2.2.5G(2)", "G", "from paragraph \\(1\\), not \\(2\\)"),
        (RISKS, "BCOBS 2.3.1R(2)", "R", "it is in BCOBS 2.3.1A"),  # the near-identical sibling
        (PARA_1, "BCOBS 2.2.5G(3)", "G", "no paragraph"),
    ],
)
def test_wrong_attribution_is_caught(quote, citation, kind, message):
    check = check_citation(quote, citation, kind, SOURCE)
    assert check.quote_verified and not check.provision_verified
    assert len(check.issues) == 1
    assert re.search(message, check.issues[0])


def test_guidance_presented_as_a_rule_is_caught():
    check = check_citation(OVERDRAFT, "BCOBS 2.2.6G", "R", SOURCE)
    assert check.source_type == "G"
    assert "the source marks it G" in check.issues[0]


def test_wrong_letter_in_the_citation_is_caught():
    check = check_citation(OVERDRAFT, "BCOBS 2.2.6R", "G", SOURCE)
    assert "wrong type letter" in check.issues[0]


@pytest.mark.parametrize("quote", ["a", "a communication", "firms must always warn of risk"])
def test_trivial_or_invented_quotes_fail(quote):
    assert not check_citation(quote, "BCOBS 2.2.1R", "R", SOURCE).quote_verified


def test_quote_across_two_provisions_fails():
    quote = "fair, clear and not misleading. BCOBS 2.2.2 G The fair, clear"
    assert not check_citation(quote, "BCOBS 2.2.1R", "R", SOURCE).provision_verified


def test_quotes_match_whole_words_only():
    assert not quote_in_text("rate", "We guarantee accurate corporate rates")
    assert quote_in_text("rates", "We guarantee accurate corporate rates.")


def test_find_quote_returns_positions_in_the_original_text():
    text = "We are  “secure”. Truly secure."
    assert [text[a:b] for a, b in find_quote('are "secure"', text)] == ["are  “secure”"]
    assert len(find_quote("SECURE", text)) == 2
    assert find_quote("cure", text) == [] and find_quote(" ", text) == []


@pytest.mark.parametrize(
    "quote, problem",
    [
        ("100% secure", None),
        ("fees", None),  # one word can be the problem text of a concern
        ("£2", None),
        (".", "no meaningful words"),
        ("to the", "no meaningful words"),
        ("risk free", "not found"),
        ("guaranteed", 'leaves out the "not"'),
        ("not guaranteed", None),
        ("hidden fees", 'leaves out the "no"'),
    ],
)
def test_evidence_must_mean_something(quote, problem):
    ad = "Send £2 to the EU. Rates are not guaranteed. No hidden fees. 100% secure."
    found = evidence_issue(quote, ad)
    assert found is None if problem is None else problem in found


def test_quote_is_fine_if_the_same_words_also_appear_without_the_negation():
    assert evidence_issue("guaranteed", "Guaranteed rates! Delivery is not guaranteed.") is None


def test_one_word_is_too_little_where_a_phrase_is_required():
    assert "single word" in evidence_issue("fees", "Low fees", min_words=2)
    assert evidence_issue("Low fees", "Low fees", min_words=2) is None


def _uncovered(*citations):
    return [f"{p.provision_id}" + (f"({label})" if label else "") for p, label in uncovered_provisions(citations, SOURCE)]


def test_every_provision_is_uncovered_without_rules():
    found = _uncovered()
    assert len(found) == 36  # 15 provisions without sub-paragraphs, and 21 sub-paragraphs in the other 8
    assert "BCOBS 2.2.1" in found and "BCOBS 2.3.1A(4)" in found


def test_a_rule_covers_only_the_sub_paragraph_it_cites():
    found = _uncovered(("BCOBS 2.2.1R", FAIR), ("BCOBS 2.2.5G(1)", PARA_1))
    assert "BCOBS 2.2.1" not in found and "BCOBS 2.2.5(1)" not in found
    assert "BCOBS 2.2.5(2)" in found


def test_a_citation_without_a_sub_paragraph_covers_only_what_it_quotes():
    assert "BCOBS 2.2.5(1)" not in _uncovered(("BCOBS 2.2.5G", PARA_1))
    # The shared opening words say nothing about which paragraph the rule tests.
    assert {"BCOBS 2.2.5(1)", "BCOBS 2.2.5(2)"} <= set(_uncovered(("BCOBS 2.2.5G", STEM)))
