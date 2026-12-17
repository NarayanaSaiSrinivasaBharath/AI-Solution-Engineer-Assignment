"""UI smoke tests with Streamlit's AppTest, in fixture mode (no network)."""

from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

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
    assert "NOT found verbatim" in _texts(at.warning)  # fixture rule R03

    at.switch_page("views/check.py").run()
    assert not at.exception
    next(b for b in at.button if b.label == "Run check").click().run()
    assert not at.exception

    at.switch_page("views/results.py").run()
    assert not at.exception
    assert "FIXTURE OUTPUT" in _texts(at.warning)
    assert any("Potential concern" in e.label for e in at.expander)


def test_results_without_check_prompts_user(monkeypatch):
    at = _app(monkeypatch)
    at.switch_page("views/results.py").run()
    assert "No results yet" in _texts(at.info)


def test_how_it_works_shows_prompts(monkeypatch):
    at = _app(monkeypatch)
    at.switch_page("views/how_it_works.py").run()
    assert not at.exception
    assert any("extraction_v1" in e.label for e in at.expander)


def test_missing_key_shows_config_error(monkeypatch):
    at = _app(monkeypatch, provider="anthropic")
    assert "ANTHROPIC_API_KEY" in _texts(at.error)
