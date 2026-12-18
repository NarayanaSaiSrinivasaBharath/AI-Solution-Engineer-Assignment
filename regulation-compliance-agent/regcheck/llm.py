"""The single seam between the pipeline and any LLM provider.

The pipeline only ever calls ``client.generate(system=..., user=..., schema=...)``
and gets back a validated Pydantic object, or one of three typed errors.
Nothing else in the code knows which provider is in use.

Providers:
* ``fake``  - replays labelled JSON fixtures from ``fixtures/``. No network,
              no key. Used for tests and for running the UI without a key.
              Its output is NOT model output and the UI says so.
* real provider - added in checkpoint 1, once we know which API key is
              available. Only a provider that has actually been tested will
              be listed as supported.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


class LLMError(Exception):
    """Base class: every LLM failure the UI must show to the user."""


class LLMConfigError(LLMError):
    """Missing/invalid configuration, e.g. no API key or unknown provider."""


class LLMCallError(LLMError):
    """The provider call failed: auth, rate limit, network, model error."""


class LLMOutputError(LLMError):
    """The model answered, but not in the required structure."""


class LLMClient(Protocol):
    model_name: str

    def generate(self, *, system: str, user: str, schema: type[T]) -> T:
        """Return ``schema`` validated from the model's answer, or raise LLMError."""
        ...


class FakeLLM:
    """Deterministic stand-in for a real model, driven by JSON fixtures.

    Fixtures are looked up by schema class name, e.g. ``ExtractionOutput.json``.
    Keys starting with ``_`` (like ``_fixture_note``) are stripped before
    validation so fixtures can carry a visible label.

    ``calls`` records which schemas were requested, so tests can prove, for
    example, that evaluating a second ad triggers no extraction call.
    """

    model_name = "fake-fixtures"

    def __init__(self, fixtures: Mapping[str, object]):
        self._fixtures = dict(fixtures)
        self.calls: list[str] = []

    @classmethod
    def from_dir(cls, directory: Path = DEFAULT_FIXTURES_DIR) -> "FakeLLM":
        if not directory.is_dir():
            raise LLMConfigError(f"Fixture directory not found: {directory}")
        fixtures: dict[str, object] = {}
        for path in sorted(directory.glob("*.json")):
            try:
                fixtures[path.stem] = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                # Keep it: the error surfaces as LLMOutputError when requested,
                # mimicking a model returning malformed JSON.
                fixtures[path.stem] = exc
        return cls(fixtures)

    def generate(self, *, system: str, user: str, schema: type[T]) -> T:
        name = schema.__name__
        self.calls.append(name)
        if name not in self._fixtures:
            raise LLMOutputError(f"No fixture for schema {name!r}")
        raw = self._fixtures[name]
        if isinstance(raw, Exception):
            raise LLMOutputError(f"Fixture for {name!r} is not valid JSON: {raw}")
        if isinstance(raw, dict):
            raw = {k: v for k, v in raw.items() if not k.startswith("_")}
        try:
            return schema.model_validate(raw)
        except ValidationError as exc:
            raise LLMOutputError(f"Output does not match {name}: {exc}") from exc


DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"


class AnthropicLLM:
    """Real provider. Structured output via tool use.

    The Pydantic schema becomes the tool's ``input_schema`` and the model is
    instructed to call that tool, so the answer arrives as JSON arguments rather
    than free text.
    We still validate with Pydantic: the API constrains the model, it does not replace
    our own check (decision 5).

    The application selects this adapter with ``LLM_PROVIDER=anthropic``.
    Fixture mode remains independently selectable for offline tests and demos.
    """

    def __init__(self, api_key: str, model: str = DEFAULT_ANTHROPIC_MODEL, max_tokens: int = 4096):
        try:
            import anthropic  # lazy: the fake provider must work without the SDK installed
        except ImportError as exc:
            raise LLMConfigError("Install the SDK: pip install anthropic") from exc
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key)
        self.model_name = model
        self._max_tokens = max_tokens

    def generate(self, *, system: str, user: str, schema: type[T]) -> T:
        tool_name = f"return_{schema.__name__}"
        try:
            response = self._client.messages.create(
                model=self.model_name,
                max_tokens=self._max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                tools=[
                    {
                        "name": tool_name,
                        "description": f"Return the {schema.__name__} result.",
                        "input_schema": schema.model_json_schema(),
                    }
                ],
                tool_choice={"type": "auto"},
            )
        except self._anthropic.APIError as exc:
            raise LLMCallError(f"Anthropic call failed: {exc}") from exc

        block = next((b for b in response.content if b.type == "tool_use"), None)
        if block is None:
            raise LLMOutputError("Model returned no tool call")
        if response.stop_reason == "max_tokens":
            raise LLMOutputError("Output truncated (max_tokens reached)")
        try:
            return schema.model_validate(block.input)
        except ValidationError as exc:
            raise LLMOutputError(f"Output does not match {schema.__name__}: {exc}") from exc


# Anthropic is the live provider; fake replays fixtures for offline tests/demos.
SUPPORTED_PROVIDERS = ("fake", "anthropic")


def get_client(env: Mapping[str, str] | None = None) -> LLMClient:
    """Build the client named by LLM_PROVIDER (default: fake)."""
    env = os.environ if env is None else env
    provider = env.get("LLM_PROVIDER", "fake").strip().lower()

    if provider == "fake":
        return FakeLLM.from_dir()

    if provider == "anthropic":
        if not env.get("ANTHROPIC_API_KEY"):
            raise LLMConfigError("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set")
        model = env.get("ANTHROPIC_MODEL") or DEFAULT_ANTHROPIC_MODEL
        return AnthropicLLM(api_key=env["ANTHROPIC_API_KEY"], model=model)

    if provider == "openai":
        raise LLMConfigError("The openai adapter is not implemented; use anthropic or fake")

    raise LLMConfigError(
        f"Unknown LLM_PROVIDER {provider!r}; supported: {', '.join(SUPPORTED_PROVIDERS)}"
    )
