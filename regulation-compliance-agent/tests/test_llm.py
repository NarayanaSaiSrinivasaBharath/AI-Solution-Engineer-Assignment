"""Checks on the LLM seam, using the fixture-driven FakeLLM (no network)."""

from pathlib import Path

import pytest

from regcheck.llm import MAX_RETRIES, PLACEHOLDER_KEY, TIMEOUT_SECONDS, FakeLLM, LLMConfigError, LLMOutputError, get_client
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


def test_placeholder_key_from_env_example_is_a_config_error():
    with pytest.raises(LLMConfigError, match="ANTHROPIC_API_KEY"):
        get_client(env={"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": PLACEHOLDER_KEY})


def test_placeholder_matches_env_example():
    example = Path(__file__).resolve().parent.parent / ".env.example"
    assert f"ANTHROPIC_API_KEY={PLACEHOLDER_KEY}" in example.read_text(encoding="utf-8")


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


def test_anthropic_uses_structured_tool_and_validates():
    adapter, create = _adapter(_reply(GOOD))
    out = adapter.generate(system="s", user="u", schema=ExtractionOutput)
    assert out.rules[0].provision_id == "p"
    # Forced tool choice is rejected by this model, so "auto" it is; one call at most.
    assert create.kwargs["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    tool = create.kwargs["tools"][0]
    assert tool["strict"] is True
    assert tool["input_schema"]["additionalProperties"] is False


@pytest.mark.parametrize("schema", [ExtractionOutput, EvaluationOutput])
def test_every_field_is_required_in_the_schema_sent(schema):
    # Live defect: with strict mode, optional fields such as marketing_evidence were left out.
    sent = AnthropicLLM(api_key="test-key-not-real")._strict_schema(schema)
    parts = [p for p in (sent, *sent["$defs"].values()) if "properties" in p]
    assert len(parts) >= 2
    assert all(p["required"] == list(p["properties"]) for p in parts)


def test_anthropic_client_has_a_bounded_wait():
    client = AnthropicLLM(api_key="test-key-not-real")._client
    assert (client.timeout, client.max_retries) == (TIMEOUT_SECONDS, MAX_RETRIES)


def test_calls_are_logged_without_content_or_key(caplog):
    adapter, _ = _adapter(_reply(GOOD))
    with caplog.at_level("INFO", logger="regcheck"):
        adapter.generate(system="SYS-TEXT", user="AD-TEXT", schema=ExtractionOutput)
    assert "schema=ExtractionOutput" in caplog.text and "seconds=" in caplog.text
    for secret in ("SYS-TEXT", "AD-TEXT", "test-key-not-real"):
        assert secret not in caplog.text


def test_anthropic_bad_shape_is_output_error():
    adapter, _ = _adapter(_reply({"rules": [{"provision_id": "p", "quote_verified": True}]}))
    with pytest.raises(LLMOutputError):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)


def test_anthropic_truncation_is_output_error():
    adapter, _ = _adapter(_reply(GOOD, stop="max_tokens"))
    with pytest.raises(LLMOutputError, match="truncated"):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)


def test_truncation_is_reported_even_without_a_tool_call():
    adapter, _ = _adapter(SimpleNamespace(stop_reason="max_tokens", content=[]))
    with pytest.raises(LLMOutputError, match="truncated"):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)


def test_anthropic_api_failure_is_call_error(caplog):
    import anthropic

    err = anthropic.APIConnectionError(request=SimpleNamespace())
    adapter, _ = _adapter(error=err)
    with caplog.at_level("INFO", logger="regcheck"), pytest.raises(LLMCallError):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)
    assert "error=APIConnectionError" in caplog.text


def _status_error(name, status, text="raw provider text"):
    import anthropic
    import httpx

    response = httpx.Response(status, request=httpx.Request("POST", "https://example.test"))
    return getattr(anthropic, name)(text, response=response, body=None)


@pytest.mark.parametrize(
    "name, status, text, expected",
    [
        ("AuthenticationError", 401, "raw provider text", "API key was rejected"),
        ("PermissionDeniedError", 403, "raw provider text", "not allowed"),
        ("NotFoundError", 404, "raw provider text", "ANTHROPIC_MODEL"),
        ("RateLimitError", 429, "raw provider text", "usage limit"),
        ("BadRequestError", 400, "Your credit balance is too low", "out of credit"),
        ("BadRequestError", 400, "raw provider text", "error 400"),
        ("InternalServerError", 529, "raw provider text", "busy"),
    ],
)
def test_provider_errors_say_what_to_do_without_the_raw_text(name, status, text, expected):
    adapter, _ = _adapter(error=_status_error(name, status, text))
    with pytest.raises(LLMCallError, match=expected) as caught:
        adapter.generate(system="s", user="u", schema=ExtractionOutput)
    assert text not in str(caught.value)


def test_timeout_is_not_reported_as_a_connection_problem():
    import anthropic

    adapter, _ = _adapter(error=anthropic.APITimeoutError(request=SimpleNamespace()))
    with pytest.raises(LLMCallError, match="too long to reply"):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)


def test_refusal_is_reported_as_such():
    adapter, _ = _adapter(SimpleNamespace(stop_reason="refusal", content=[]))
    with pytest.raises(LLMOutputError, match="declined"):
        adapter.generate(system="s", user="u", schema=ExtractionOutput)


def test_bad_shape_message_and_log_leave_out_the_reply(caplog):
    adapter, _ = _adapter(_reply({"rules": [{"provision_id": ["REPLY-TEXT"]}]}))
    with caplog.at_level("INFO", logger="regcheck"), pytest.raises(LLMOutputError, match="expected format") as caught:
        adapter.generate(system="s", user="u", schema=ExtractionOutput)
    assert "rules.0.provision_id" in caplog.text
    assert "REPLY-TEXT" not in caplog.text + str(caught.value)
