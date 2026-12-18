"""The downloadable report, suggested next steps, and errors for missing app files."""

from typing import get_args

import pytest

from regcheck.assess import NEXT_STEP, next_steps
from regcheck.evaluate import evaluate_ad
from regcheck.extract import extract_rules, load_source
from regcheck.llm import FakeLLM
from regcheck.models import EvidenceCheck, OverallOutcome
from regcheck.prompts import load_prompt
from regcheck.validation import InputError
from views.common import EXAMPLE_ADS
from views.report import build_report_html

AD = EXAMPLE_ADS["Payments: absolute claims"]


@pytest.fixture()
def rule_set():
    return extract_rules(FakeLLM.from_dir(), load_source())


@pytest.fixture()
def report(rule_set):
    return evaluate_ad(FakeLLM.from_dir(), rule_set, AD)


def test_every_outcome_has_a_next_step():
    assert set(NEXT_STEP) == set(get_args(OverallOutcome))


def test_best_outcome_still_points_to_normal_approval():
    assert "does not replace" in NEXT_STEP["no_concerns_identified"]


def test_concerns_also_mention_unclear_scope_and_unevaluated_rules(report):
    report.overall.outcome = "concerns_identified"
    report.scope_assessment.source_covers_product = "yes"
    assert len(next_steps(report)) == 1
    report.scope_assessment.source_covers_product = "unclear"
    report.findings[0].status = "evaluation_failed"
    assert len(next_steps(report)) == 3


def test_report_has_every_finding_and_how_it_was_made(rule_set, report):
    page = build_report_html(report, rule_set, AD, fixture=False)
    for finding in report.findings:
        assert f"<h4>{finding.rule_id} " in page
    for text in ("Suggested next step", report.model_name, report.prompt_version, report.ad_sha256, "not a compliance clearance"):
        assert text in page
    assert "SAMPLE OUTPUT" not in page


def test_report_lists_provisions_nobody_has_reviewed(rule_set, report):
    page = build_report_html(report, rule_set, AD, fixture=False)
    assert "not yet reviewed" in page and "<li>BCOBS 2.2.2G</li>" in page
    for gap in rule_set.gaps:
        gap.reviewed = True
    assert "not yet reviewed" not in build_report_html(report, rule_set, AD, fixture=False)


def test_fixture_report_is_labelled(rule_set, report):
    assert "SAMPLE OUTPUT" in build_report_html(report, rule_set, AD, fixture=True)


def test_report_escapes_text_from_the_ad_and_the_model(rule_set, report):
    bad = "<img src=x onerror=alert(1)>"
    finding = report.findings[0]
    finding.reasoning = finding.missing_information = bad
    finding.evidence = [EvidenceCheck(quote=bad, verified=True), EvidenceCheck(quote=bad, verified=False)]
    report.scope_assessment.note = bad
    report.execution_issues = [bad]
    report.overall.reasons = [bad]
    rule_set.rules[0].requirement = bad
    page = build_report_html(report, rule_set, f"Buy {bad} now", fixture=False)
    assert "<img" not in page
    assert page.count("&lt;img") >= 8


def test_missing_app_files_give_a_clear_error(tmp_path):
    with pytest.raises(InputError, match="missing or unreadable"):
        load_source(tmp_path / "gone.txt")
    with pytest.raises(InputError, match="missing or unreadable"):
        load_prompt("gone", tmp_path)


def test_report_shows_a_doubtful_not_applicable(rule_set, report):
    report.findings[0].applicability_issue = "the copy mentions <interest>"
    page = build_report_html(report, rule_set, AD, fixture=False)
    assert "Decide whether this rule applies" in page and "&lt;interest&gt;" in page


def test_report_with_excluded_rules_is_labelled_partial(rule_set):
    assert "Partial assessment" not in build_report_html(evaluate_ad(FakeLLM.from_dir(), rule_set, AD), rule_set, AD, fixture=False)
    rule_set.rules[2].included = False
    page = build_report_html(evaluate_ad(FakeLLM.from_dir(), rule_set, AD), rule_set, AD, fixture=False)
    assert "<h2>Partial assessment: " in page and "<h2>Overall" not in page
    assert "Rules excluded by the reviewer, not evaluated" in page and "R03 · " in page
