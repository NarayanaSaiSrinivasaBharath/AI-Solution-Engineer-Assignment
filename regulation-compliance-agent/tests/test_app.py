"""UI smoke tests with Streamlit's AppTest, in fixture mode (no network)."""

from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

from regcheck.models import EvidenceCheck

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _texts(elements):
    return " ".join(e.value for e in elements)


def _app(monkeypatch, provider="fake"):
    st.cache_resource.clear()  # the client is cached process-wide
    monkeypatch.setenv("LLM_PROVIDER", provider)
    # Empty, not unset: load_dotenv() must not pull a real key from a local .env into tests.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    return AppTest.from_file(APP, default_timeout=30).run()


def test_full_flow_in_fixture_mode(monkeypatch):
    at = _app(monkeypatch)
    assert not at.exception
    assert "FIXTURE MODE" in _texts(at.warning)

    at.button[0].click().run()  # Extract rules
    assert not at.exception
    assert "failed source verification" not in _texts(at.warning)

    at.switch_page("views/check.py").run()
    assert not at.exception
    next(b for b in at.button if b.label == "Run check").click().run()
    assert not at.exception

    at.switch_page("views/results.py").run()
    assert not at.exception
    assert "FIXTURE OUTPUT" in _texts(at.warning)
    assert "Potential concern" in _texts(at.subheader)


def _checked_app(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    at.switch_page("views/check.py").run()
    next(b for b in at.button if b.label == "Run check").click().run()
    return at


def test_findings_are_grouped_with_concerns_first_and_every_rule_shown(monkeypatch):
    at = _checked_app(monkeypatch)
    report = at.session_state["report"].model_copy(deep=True)
    statuses = ("not_applicable", "no_concern_identified", "potential_concern")
    for finding, status in zip(report.findings, statuses):
        finding.status = status
    at.session_state["report"] = report
    at.switch_page("views/results.py").run()
    assert not at.exception
    groups = [s.value for s in at.subheader if s.value.endswith("(1)")]
    assert ["Potential concern" in groups[0], "No concern" in groups[1]] == [True, True]
    assert "Not applicable" in groups[2]
    concern = next(e for e in at.expander if "R03" in e.label)
    assert concern.proto.expanded
    skipped = next(e for e in at.expander if "R01" in e.label)  # a row of its own, like any other
    assert "Reasoning" in _texts(skipped.markdown) and "The rule applies when" in _texts(skipped.markdown)


def test_unverified_rule_is_marked_in_its_finding_heading(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    rule_set = at.session_state["rule_set"].model_copy(deep=True)
    rule_set.rules[0].verification_issues = ["Source quote not found"]
    at.session_state["rule_set"] = rule_set
    at.switch_page("views/check.py").run()
    next(b for b in at.button if b.label == "Run check").click().run()
    at.switch_page("views/results.py").run()
    assert any("R01" in e.label and "unverified rule" in e.label for e in at.expander)


def _set_included(at, index, value):
    # AppTest cannot click a data_editor cell, so change the state that the editor writes to.
    rule_set = at.session_state["rule_set"].model_copy(deep=True)
    rule_set.rules[index].included = value
    at.session_state["rule_set"] = rule_set


def test_rule_that_fails_verification_is_flagged(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    rule_set = at.session_state["rule_set"].model_copy(deep=True)
    rule_set.rules[0].verification_issues = ["Source quote not found"]
    at.session_state["rule_set"] = rule_set
    at.run()
    assert "failed source verification" in _texts(at.warning)


def test_custom_copy_survives_a_visit_to_results(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    at.switch_page("views/check.py").run()
    at.text_area[0].set_value("My own advert").run()
    next(b for b in at.button if b.label == "Run check").click().run()
    at.switch_page("views/results.py").run()
    at.switch_page("views/check.py").run()
    assert at.text_area[0].value == "My own advert"


def test_results_are_withheld_when_selected_rules_change(monkeypatch):
    at = _checked_app(monkeypatch)
    _set_included(at, 0, False)
    at.switch_page("views/results.py").run()
    assert not at.exception
    assert "out of date" in _texts(at.warning)
    assert not at.metric and not at.expander  # no old findings on screen
    assert "**Last check:** out of date" in _texts(at.sidebar.markdown)

    _set_included(at, 0, True)  # same selection as the check: the results are valid again
    at.run()
    assert at.metric and "out of date" not in _texts(at.warning)


def test_out_of_scope_result_is_shown_as_an_error_not_a_success(monkeypatch):
    at = _checked_app(monkeypatch)
    report = at.session_state["report"].model_copy(deep=True)
    report.scope_assessment.source_covers_product = "no"  # the page works out the outcome itself
    at.session_state["report"] = report
    at.switch_page("views/results.py").run()
    assert "Out of scope" in _texts(at.error)
    assert not at.success


def test_empty_copy_cannot_be_checked(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    at.switch_page("views/check.py").run()
    at.text_area[0].set_value("   ").run()
    assert next(b for b in at.button if b.label == "Run check").disabled


def test_results_without_check_prompts_user(monkeypatch):
    at = _app(monkeypatch)
    at.switch_page("views/results.py").run()
    assert "No results yet" in _texts(at.info)


def test_how_it_works_shows_prompts(monkeypatch):
    at = _app(monkeypatch)
    at.switch_page("views/how_it_works.py").run()
    assert not at.exception
    assert any("extraction_v4" in e.label for e in at.expander)


def test_missing_key_shows_config_error(monkeypatch):
    at = _app(monkeypatch, provider="anthropic")
    assert "ANTHROPIC_API_KEY" in _texts(at.error)


def test_ad_quotes_are_labelled_without_a_pass_mark(monkeypatch):
    at = _checked_app(monkeypatch)
    report = at.session_state["report"].model_copy(deep=True)
    finding = report.findings[0]
    finding.status = "potential_concern"
    finding.evidence = [
        EvidenceCheck(quote="words in the ad", verified=True),
        EvidenceCheck(quote="invented words", verified=False),
    ]
    at.session_state["report"] = report
    at.switch_page("views/results.py").run()
    assert not at.exception
    blocks = [m.value for m in at.markdown]
    assert any(b.startswith("**Quoted from the ad:**") and "words in the ad" in b and "invented" not in b for b in blocks)
    assert any("not accepted" in b and "invented words" in b for b in blocks)
    assert "✅" not in " ".join(blocks)


def test_results_offer_a_next_step_and_a_report(monkeypatch):
    at = _checked_app(monkeypatch)
    at.switch_page("views/results.py").run()
    assert not at.exception
    assert "Suggested next step" in _texts(at.markdown)
    assert [b.proto.label for b in at.get("download_button")] == ["Download report"]


def test_provisions_without_a_rule_block_a_reassuring_result_until_reviewed(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    assert any("Provisions without a rule" in s.value for s in at.subheader)
    at.switch_page("views/check.py").run()
    next(b for b in at.button if b.label == "Run check").click().run()
    report = at.session_state["report"].model_copy(deep=True)
    for finding in report.findings:
        finding.status = "no_concern_identified"
    at.session_state["report"] = report
    at.switch_page("views/results.py").run()
    assert not at.success and "gave no rule" in _texts(at.warning)

    # Ticking them all changes the overall result without another paid check.
    rule_set = at.session_state["rule_set"].model_copy(deep=True)
    for gap in rule_set.gaps:
        gap.reviewed = True
    at.session_state["rule_set"] = rule_set
    at.run()
    assert not at.exception
    assert "No concerns identified" in _texts(at.success)


def test_second_ad_does_not_extract_again(monkeypatch):
    at = _checked_app(monkeypatch)
    at.switch_page("views/check.py").run()
    at.text_area[0].set_value("A second advert").run()
    next(b for b in at.button if b.label == "Run check").click().run()
    from views.common import _client

    assert _client().calls == ["ExtractionOutput", "EvaluationOutput", "EvaluationOutput"]


def test_tick_tables_are_not_rebuilt_after_each_tick(monkeypatch):
    # Found in the browser: saving a tick changed the table's input, so Streamlit reset the table
    # and dropped the next click. A changed element ID is what triggers that reset.
    at = _app(monkeypatch)
    at.button[0].click().run()
    before = [t.proto.id for t in at.get("arrow_data_frame")]
    assert len(before) == 2 and all(before)
    at.session_state["rule_set"].rules[0].included = False
    at.session_state["rule_set"].gaps[0].reviewed = True
    at.run()
    assert [t.proto.id for t in at.get("arrow_data_frame")] == before


def test_choices_on_the_rules_page_survive_leaving_and_returning(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    at.session_state["rule_set"].rules[0].included = False
    at.session_state["rule_set"].gaps[0].reviewed = True
    at.switch_page("views/check.py").run()
    assert "**2** active" in _texts(at.markdown)
    at.switch_page("views/rules.py").run()
    assert not at.exception
    rules_table, gaps_table = at.dataframe
    assert list(rules_table.value["Use"]) == [False, True, True]
    assert list(gaps_table.value["Reviewed"])[:2] == [True, False]
    rule_set = at.session_state["rule_set"]
    assert [r.included for r in rule_set.rules] == [False, True, True]
    assert rule_set.gaps[0].reviewed and not rule_set.gaps[1].reviewed


def test_doubtful_not_applicable_is_explained_and_not_hidden(monkeypatch):
    at = _checked_app(monkeypatch)
    report = at.session_state["report"].model_copy(deep=True)
    report.findings[2].status = "not_applicable"
    report.findings[2].applicability_issue = "it applies to all copy"
    at.session_state["report"] = report
    at.switch_page("views/results.py").run()
    assert not at.exception
    row = next(e for e in at.expander if "R03" in e.label)
    assert row.proto.expanded and "Decide whether this rule applies" in _texts(row.markdown)


def test_every_rule_is_checked_by_default(monkeypatch):
    at = _checked_app(monkeypatch)
    rule_set, report = at.session_state["rule_set"], at.session_state["report"]
    assert all(r.included for r in rule_set.rules)
    assert [f.rule_id for f in report.findings] == [r.rule_id for r in rule_set.rules]
    at.switch_page("views/results.py").run()
    assert "Partial assessment" not in _texts(at.error) and "Excluded" not in _texts(at.subheader)


def test_excluding_a_rule_is_labelled_a_partial_assessment(monkeypatch):
    at = _app(monkeypatch)
    at.button[0].click().run()
    _set_included(at, 2, False)
    at.switch_page("views/check.py").run()
    assert "partial assessment" in _texts(at.warning)
    next(b for b in at.button if b.label == "Run check").click().run()
    at.switch_page("views/results.py").run()
    assert not at.exception
    assert "**Partial assessment: potential concerns identified**" in _texts(at.error)
    assert "Excluded by the reviewer, not evaluated (1)" in _texts(at.subheader)
    assert any(m.value.startswith("- R03") for m in at.markdown)
