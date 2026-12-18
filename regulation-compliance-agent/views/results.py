"""Page 3: findings, with the reasoning and validation for each."""

from collections import Counter

import streamlit as st

from regcheck.assess import next_steps
from views.common import (
    OUTCOME_DISPLAY,
    STATUS_LABEL,
    STATUS_SHORT,
    current_report,
    current_rule_set,
    get_llm,
    headline,
    highlight,
    is_fixture,
    page_header,
    plain,
    report_is_stale,
    shorten,
    sidebar_status,
)
from views.report import build_report_html

client = get_llm()
page_header("3 · Results", client)
sidebar_status(client)

report = current_report(client)
rule_set = current_rule_set(client)
if report is None or rule_set is None:
    if report_is_stale(client):
        st.warning("The selected rules changed after the last check, so its results are out of date. Run the check again.")
    else:
        st.info("No results yet. Run a check first.")
    st.page_link("views/check.py", label="← Go to Check copy")
    st.stop()

ad_text: str = st.session_state.get("report_ad", "")
if is_fixture(client):
    st.warning("FIXTURE OUTPUT: these findings are canned and unrelated to the copy.")

# ---- summary ----------------------------------------------------------------
show_box = OUTCOME_DISPLAY[report.overall.outcome][0]
show_box("\n".join([f"**{headline(report, rule_set)}**", "", *(f"- {r}" for r in report.overall.reasons)]))

with st.container(border=True):
    st.markdown("\n".join(["**Suggested next step**", "", *(f"- {step}" for step in next_steps(report))]))
    st.download_button(
        "Download report",
        build_report_html(report, rule_set, ad_text, fixture=is_fixture(client)),
        file_name=f"copy-check-{report.created_at:%Y%m%d-%H%M%S}.html",
        mime="text/html",
        on_click="ignore",  # keep the page as it is
        help="A web page with the copy, findings and rules used. Open it in any browser, or print it to PDF.",
    )
    st.caption("Results are not saved. They are lost if you refresh the page.")

counts = Counter(f.status for f in report.findings)
cols = st.columns(len(STATUS_SHORT))
for col, (status, label) in zip(cols, STATUS_SHORT.items()):
    col.metric(label, counts.get(status, 0))

scope = report.scope_assessment
if scope:
    msg = f"**Scope:** {plain(scope.product_type.rstrip('.'))}. Source covers it: **{scope.source_covers_product}**. {plain(scope.note)}"
    (st.info if scope.source_covers_product == "yes" else st.warning)(msg)

for title, issues in (
    ("Technical problems with this run", report.execution_issues),
    ("Quotes or rules that could not be verified", report.grounding_issues),
):
    if issues:
        with st.expander(f"{title} ({len(issues)})", expanded=True):
            for issue in issues:
                st.write(f"- {plain(issue)}")
if not report.execution_issues and not report.grounding_issues:
    st.info("Validation: every rule has one finding, and all quotes were verified.")

# ---- the copy, with verified evidence highlighted ----------------------------
st.subheader("The copy, with quoted evidence highlighted")
marked = highlight(ad_text, [e.quote for f in report.findings for e in f.evidence if e.verified])
# st.html, not st.markdown: the copy must never be interpreted as Markdown.
st.html(f"<div style='padding:0.75rem;border:1px solid #ddd;border-radius:6px;white-space:pre-wrap'>{marked}</div>")
if ad_text and not any(e.verified for f in report.findings for e in f.evidence):
    st.caption("No quoted evidence could be matched in this copy.")

# ---- findings, most important first -------------------------------------------
rules_by_id = {r.rule_id: r for r in rule_set.rules}


def show_finding(finding) -> None:
    rule = rules_by_id.get(finding.rule_id)
    st.markdown(f"**Reasoning:** {plain(finding.reasoning)}")
    # No tick on a verified quote: under a red heading it reads as "passed the rule".
    for label, verified in (("Quoted from the ad:", True), ("⚠️ Quoted by the model, but not accepted:", False)):
        quotes = [f"- “{plain(ev.quote)}”" + (f" {plain(ev.issue)}" if ev.issue else "") for ev in finding.evidence if ev.verified == verified]
        if quotes:
            st.markdown("\n".join([f"**{label}**", "", *quotes]))
    if finding.applicability_issue:
        st.markdown(f"⚠️ **Decide whether this rule applies:** {plain(finding.applicability_issue)}.")
    if finding.missing_information:
        st.markdown(f"**Missing information:** {plain(finding.missing_information)}")
    if rule:
        st.markdown(f"**Rule:** {plain(rule.requirement)}")
        st.markdown(f"**Test question:** {plain(rule.test_question)}")
        if finding.status == "not_applicable":
            st.markdown(f"**The rule applies when:** {plain(rule.applies_when)}")
    if rule and not rule.grounded:
        st.caption("⚠️ This rule failed source verification: " + plain("; ".join(rule.verification_issues)))


def reference(finding) -> str:
    rule = rules_by_id.get(finding.rule_id)
    if rule is None:
        return finding.rule_id
    mark = "" if rule.grounded else " · ⚠️ unverified rule"
    return f"{finding.rule_id} · {plain(rule.provision_id)}{mark}"


for status in STATUS_SHORT:
    group = [f for f in report.findings if f.status == status]
    if not group:
        continue
    label = f"{STATUS_LABEL[status]} ({len(group)})"
    st.subheader(label)
    for finding in group:
        rule = rules_by_id.get(finding.rule_id)
        title = f"{plain(shorten(rule.requirement, 55))} · {reference(finding)}" if rule else reference(finding)
        needs_attention = status in ("potential_concern", "evaluation_failed") or finding.applicability_issue
        with st.expander(title, expanded=bool(needs_attention)):
            show_finding(finding)

if rule_set.excluded_rules:
    st.subheader(f"🚫 Excluded by the reviewer, not evaluated ({len(rule_set.excluded_rules)})")
    for rule in rule_set.excluded_rules:
        st.markdown(f"- {rule.rule_id} · {plain(rule.provision_id)}: {plain(rule.requirement)}")
