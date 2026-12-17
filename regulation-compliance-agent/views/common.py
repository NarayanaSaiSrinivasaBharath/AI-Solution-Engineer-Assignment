"""Helpers shared by all pages. No pipeline logic here, only session-state plumbing."""

from __future__ import annotations

import streamlit as st

from regcheck.evaluate import DEFAULT_PROMPT as EVAL_PROMPT
from regcheck.extract import DEFAULT_PROMPT as EXTRACT_PROMPT
from regcheck.extract import load_source, sha256_text
from regcheck.llm import LLMClient, LLMError, get_client
from regcheck.models import SCHEMA_VERSION, Report, RuleSet, make_cache_key

STATUS_LABEL = {
    "potential_concern": "🔴 Potential concern",
    "no_concern_identified": "🟢 No concern identified",
    "insufficient_evidence": "🟡 Insufficient evidence",
    "not_applicable": "⚪ Not applicable",
    "evaluation_failed": "⚠️ Evaluation failed",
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
    report = st.session_state.get("report")
    st.sidebar.markdown("**Last check:** " + ("available" if report else "none"))
    st.sidebar.caption("Synthetic copy and public FCA text only. Not legal advice.")


def source_text() -> str:
    return load_source()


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


def current_report() -> Report | None:
    return st.session_state.get("report")
