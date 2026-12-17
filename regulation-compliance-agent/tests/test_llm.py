"""Checks on the LLM seam, using the fixture-driven FakeLLM (no network)."""

import pytest

from regcheck.llm import FakeLLM, LLMConfigError, LLMOutputError, get_client
from regcheck.models import EvaluationOutput, ExtractionOutput


def test_default_provider_is_fake():
    client = get_client(env={})
    assert isinstance(client, FakeLLM)


def test_fixtures_validate_against_schemas():
    client = FakeLLM.from_dir()
    extraction = client.generate(system="s", user="u", schema=ExtractionOutput)
    evaluation = client.generate(system="s", user="u", schema=EvaluationOutput)
    assert len(extraction.rules) == 3
    assert len(evaluation.findings) == 3


def test_calls_are_recorded():
    client = FakeLLM.from_dir()
    client.generate(system="s", user="u", schema=EvaluationOutput)
    assert client.calls == ["EvaluationOutput"]


def test_malformed_output_raises_output_error():
    client = FakeLLM({"ExtractionOutput": {"rules": [{"provision_id": "x"}]}})
    with pytest.raises(LLMOutputError):
        client.generate(system="s", user="u", schema=ExtractionOutput)


def test_missing_fixture_raises_output_error():
    client = FakeLLM({})
    with pytest.raises(LLMOutputError):
        client.generate(system="s", user="u", schema=ExtractionOutput)


def test_real_provider_without_key_raises_config_error():
    with pytest.raises(LLMConfigError, match="ANTHROPIC_API_KEY"):
        get_client(env={"LLM_PROVIDER": "anthropic"})


def test_openai_is_not_implemented():
    with pytest.raises(LLMConfigError, match="not implemented"):
        get_client(env={"LLM_PROVIDER": "openai"})


def test_unknown_provider_raises_config_error():
    with pytest.raises(LLMConfigError, match="Unknown"):
        get_client(env={"LLM_PROVIDER": "acme"})


# --- Anthropic adapter: offline checks with a stub client (no network, no key) ---

from types import SimpleNamespace  # noqa: E402

from regcheck.llm import AnthropicLLM, LLMCallError  # noqa: E402


def _adapter(response=None, error=None):
    adapter = AnthropicLLM(api_key="test-key-not-real")

    def create(**kwargs):
        create.kwargs = kwargs
        if error:
            raise error
        return response

    adapter._client = SimpleNamespace(messages=SimpleNamespace(create=create))
    return adapter, create


def _reply(payload, stop="tool_use"):
    return SimpleNamespace(
        stop_reason=stop, content=[SimpleNamespace(type="tool_use", input=payload)]
    )


GOOD = {
    "rules": [
        {
            "provision_id": "p",
            "provision_type": "R",
            "source_quote": "q",
            "requirement": "r",
            "test_question": "t?",
            "applies_when": "a",
        }
    ]
}


def test_anthropic_forces_tool_and_validates():
    adapter, create = _adapter(_reply(GOOD))
    out = adapter.generate(system="s", user="u", schema=ExtractionOutput)
    assert out.rules[0].provision_id == "p"
    assert create.kwargs["tool_choice"] == {"type": "tool", "name": "return_ExtractionOutput"}


def test_anthropic_bad_shape_is_output_error():
    adapter, _ = _adapter(_reply({"rules": [{"provision_id": "p", "quote_verified": True}]}))
    with pytest.raises(LLMOutputError):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)


def test_anthropic_truncation_is_output_error():
    adapter, _ = _adapter(_reply(GOOD, stop="max_tokens"))
    with pytest.raises(LLMOutputError, match="truncated"):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)


def test_anthropic_api_failure_is_call_error():
    import anthropic

    err = anthropic.APIConnectionError(request=SimpleNamespace())
    adapter, _ = _adapter(error=err)
    with pytest.raises(LLMCallError):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)
