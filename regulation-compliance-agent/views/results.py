"""Page 3: findings, with the reasoning and validation for each."""

from collections import Counter

import streamlit as st

from views.common import (
    OUTCOME_DISPLAY,
    STATUS_LABEL,
    current_report,
    current_rule_set,
    get_llm,
    highlight,
    page_header,
    plain,
    report_is_stale,
    sidebar_status,
)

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
if is_fixture := client.model_name == "fake-fixtures":
    st.warning("FIXTURE OUTPUT: these findings are canned and unrelated to the copy.")

# ---- summary ----------------------------------------------------------------
show_box, headline = OUTCOME_DISPLAY[report.overall.outcome]
show_box("\n".join([f"**Overall: {headline}**", "", *(f"- {r}" for r in report.overall.reasons)]))

counts = Counter(f.status for f in report.findings)
cols = st.columns(len(STATUS_LABEL))
for col, (status, label) in zip(cols, STATUS_LABEL.items()):
    col.metric(label, counts.get(status, 0))

scope = report.scope_assessment
if scope:
    msg = f"**Scope:** {plain(scope.product_type)}. Source covers it: **{scope.source_covers_product}**. {plain(scope.note)}"
    (st.info if scope.source_covers_product == "yes" else st.warning)(msg)

for title, issues in (
    ("Technical problems with this run", report.execution_issues),
    ("Quotes or rules that failed verification", report.grounding_issues),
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

# ---- findings -----------------------------------------------------------------
st.subheader("Findings")
only_issues = st.toggle("Show only concerns and failures", value=False)
rules_by_id = {r.rule_id: r for r in rule_set.rules}
for finding in report.regulatory_findings + report.failed_findings:
    if only_issues and finding.status not in ("potential_concern", "evaluation_failed"):
        continue
    rule = rules_by_id.get(finding.rule_id)
    title = f"{STATUS_LABEL[finding.status]} · {finding.rule_id}"
    if rule:
        title += f" · {plain(rule.provision_id)}"
    with st.expander(title, expanded=finding.status in ("potential_concern", "evaluation_failed")):
        if rule:
            st.markdown(f"**Rule:** {plain(rule.requirement)}")
            st.markdown(f"**Test question:** {plain(rule.test_question)}")
        st.markdown(f"**Reasoning:** {plain(finding.reasoning)}")
        for ev in finding.evidence:
            st.markdown(f"- {'✅' if ev.verified else '❌ not found in copy'} “{plain(ev.quote)}”")
        if finding.missing_information:
            st.markdown(f"**Missing information:** {plain(finding.missing_information)}")
        if rule and not rule.grounded:
            st.caption("⚠️ This rule failed source verification: " + plain("; ".join(rule.verification_issues)))
