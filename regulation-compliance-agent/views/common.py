"""Helpers shared by all pages. No pipeline logic here, only session-state plumbing."""

from __future__ import annotations

import html
import re

import streamlit as st

from regcheck.evaluate import DEFAULT_PROMPT as EVAL_PROMPT
from regcheck.evaluate import overall_for
from regcheck.extract import DEFAULT_PROMPT as EXTRACT_PROMPT
from regcheck.extract import load_source, sha256_text
from regcheck.llm import LLMClient, LLMError, get_client
from regcheck.models import SCHEMA_VERSION, Report, RuleSet, make_cache_key
from regcheck.validation import InputError
from regcheck.verify import find_quote

STATUS_LABEL = {
    "potential_concern": "🔴 Potential concern",
    "no_concern_identified": "🟢 No concern identified",
    "insufficient_evidence": "🟡 Insufficient evidence",
    "not_applicable": "⚪ Not applicable",
    "evaluation_failed": "⚠️ Evaluation failed",
}

# Short labels for the count row, where the full ones are cut off.
STATUS_SHORT = {
    "potential_concern": "🔴 Concern",
    "evaluation_failed": "⚠️ Failed",
    "insufficient_evidence": "🟡 Insufficient",
    "no_concern_identified": "🟢 No concern",
    "not_applicable": "⚪ N/A",
}

# How each overall outcome is shown: (Streamlit box, headline). Only one is green.
OUTCOME_DISPLAY = {
    "out_of_scope": (st.error, "Out of scope: this source cannot assess the copy"),
    "concerns_identified": (st.error, "Potential concerns identified"),
    "incomplete": (st.warning, "Incomplete: some rules have no usable finding"),
    "scope_unclear": (st.warning, "Inconclusive: this source may not cover everything in the copy"),
    "needs_review": (st.warning, "Inconclusive: human review needed"),
    "no_concerns_identified": (st.success, "No concerns identified under this source (not a clearance)"),
}

EXAMPLE_ADS = {
    "Task example (misleading, urgent, no risk warning)": (
        "Install our app and earn 12% a year, guaranteed. Thousands of investors already "
        "trust us. Sign up today, places are limited."
    ),
    "Payments: absolute claims": (
        "SwiftPay International Transfers. Send money instantly, with zero fees and guaranteed "
        "best exchange rates. Your money is 100% secure."
    ),
    "Payments: more measured": (
        "SwiftPay International Transfers. Most transfers arrive within one working day. "
        "Fees from £2.50 depending on country. Exchange rates include a margin shown before "
        "you confirm. SwiftPay Ltd is authorised by the FCA."
    ),
}

# The canned findings quote this ad. With any other text their quotes are, correctly, rejected.
FIXTURE_AD = "Payments: absolute claims"


PARTIAL = "Partial assessment"


def headline(report: Report, rule_set: RuleSet) -> str:
    """The overall result in words, labelled when the reviewer left rules out."""
    text = OUTCOME_DISPLAY[report.overall.outcome][1]
    return f"{PARTIAL}: {text[0].lower()}{text[1:]}" if rule_set.excluded_rules else f"Overall: {text}"


def plain(text: str) -> str:
    """Escape text from the ad or the model so Streamlit shows it literally.

    Unescaped, an ad could load a remote image or add links and formatting to the results page.
    """
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", " ".join(text.split()))


def shorten(text: str, limit: int) -> str:
    """The text on one line, cut at a word so it fits in a heading."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def highlight(text: str, quotes: list[str]) -> str:
    """HTML for the ad with the quotes marked. Everything from the ad is escaped."""
    merged: list[list[int]] = []
    for start, end in sorted(span for quote in quotes for span in find_quote(quote, text)):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts, position = [], 0
    for start, end in merged:
        parts += [html.escape(text[position:start]), f"<mark>{html.escape(text[start:end])}</mark>"]
        position = end
    parts.append(html.escape(text[position:]))
    return "".join(parts)


@st.cache_resource
def _client() -> LLMClient:
    return get_client()


def get_llm() -> LLMClient:
    """Return the configured client, or show a clear error and stop the page."""
    try:
        return _client()
    except LLMError as exc:
        st.error(f"LLM configuration problem: {exc}")
        st.stop()


def is_fixture(client: LLMClient) -> bool:
    return client.model_name == "fake-fixtures"


def page_header(title: str, client: LLMClient) -> None:
    st.title(title)
    if is_fixture(client):
        st.warning(
            "FIXTURE MODE: no LLM is being called. Rules and findings are hand-written fixtures, "
            "not model output, and do not respond to the text you enter. Set "
            "LLM_PROVIDER=anthropic and ANTHROPIC_API_KEY to run for real."
        )


def sidebar_status(client: LLMClient) -> None:
    st.sidebar.markdown(f"**Model:** `{client.model_name}`")
    st.sidebar.markdown(f"**Prompts:** `{EXTRACT_PROMPT}`, `{EVAL_PROMPT}`")
    rule_set = current_rule_set(client)
    st.sidebar.markdown(f"**Rules:** {len(rule_set.included_rules)} active" if rule_set else "**Rules:** not extracted")
    stale = report_is_stale(client)  # may clear a report whose rule set is gone
    state = "available" if current_report(client) else "out of date" if stale else "none"
    st.sidebar.markdown(f"**Last check:** {state}")
    st.sidebar.caption("Synthetic copy and public FCA text only. Not legal advice.")


def source_text() -> str:
    """The regulation text, or a clear error and a stopped page."""
    try:
        return load_source()
    except InputError as exc:
        st.error(str(exc))
        st.stop()


def current_rule_set(client: LLMClient) -> RuleSet | None:
    """Stored rules, but only if source, prompt, model and schema are unchanged (decision 8)."""
    rule_set: RuleSet | None = st.session_state.get("rule_set")
    if rule_set is None:
        return None
    key = make_cache_key(sha256_text(source_text()), EXTRACT_PROMPT, client.model_name, SCHEMA_VERSION)
    if rule_set.cache_key != key:
        st.session_state.pop("rule_set", None)
        st.session_state.pop("report", None)
        return None
    return rule_set


def current_report(client: LLMClient) -> Report | None:
    """The last report, but only if it was made with the rules and prompt now in use."""
    report: Report | None = st.session_state.get("report")
    rule_set = current_rule_set(client)
    if report is None or rule_set is None:
        return None
    current = (rule_set.selection_key, EVAL_PROMPT)
    if (report.selection_key, report.prompt_version) != current:
        return None
    # Reviewing a provision without a rule changes the overall result but not the findings, so
    # it is worked out again here rather than by paying for another check.
    overall = overall_for(
        rule_set, report.scope_assessment, report.findings, report.execution_issues, report.grounding_issues
    )
    return report.model_copy(update={"overall": overall})


def report_is_stale(client: LLMClient) -> bool:
    return st.session_state.get("report") is not None and current_report(client) is None
