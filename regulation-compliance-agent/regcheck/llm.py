"""The single seam between the pipeline and any LLM provider.

The pipeline only ever calls ``client.generate(system=..., user=..., schema=...)``
and gets back a validated Pydantic object, or one of three typed errors.
Nothing else in the code knows which provider is in use.

Providers:
* ``fake``  - replays labelled JSON fixtures from ``fixtures/``. No network,
              no key. Used for tests and for running the UI without a key.
              Its output is NOT model output and the UI says so.
* ``anthropic`` - the live provider. Needs ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Mapping, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

logger = logging.getLogger(__name__)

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
# Thinking is on by default for this model and counts towards max_tokens, so leave headroom.
MAX_TOKENS = 16_000
TIMEOUT_SECONDS = 180.0  # per attempt; one live extraction took 76 s. The SDK default is 10 minutes
MAX_RETRIES = 1
PLACEHOLDER_KEY = "your-anthropic-api-key"  # the value shipped in .env.example


def _call_error_message(sdk, exc: Exception) -> str:
    """What went wrong and what to do about it. The provider's own text can be long JSON."""
    if isinstance(exc, sdk.APITimeoutError):  # a subclass of APIConnectionError, so it goes first
        return "The AI service took too long to reply. Try again in a minute."
    if isinstance(exc, sdk.APIConnectionError):
        return "Could not reach the AI service. Check your internet connection, then try again."
    if isinstance(exc, sdk.AuthenticationError):
        return "The API key was rejected. Check ANTHROPIC_API_KEY in .env, then restart the app."
    if isinstance(exc, sdk.PermissionDeniedError):
        return "This API key is not allowed to make this request. Check its access in the Anthropic Console."
    if isinstance(exc, sdk.NotFoundError):
        return "The AI model was not found. Check ANTHROPIC_MODEL in .env, then restart the app."
    if isinstance(exc, sdk.RateLimitError):
        return "The AI service's usage limit was reached. Wait a minute, then try again."
    if "credit balance" in str(exc).lower():  # sent as a general 400 error, so only the text tells
        return "The Anthropic account is out of credit. Add credit in the Anthropic Console, then try again."
    status = getattr(exc, "status_code", None)
    if status and status >= 500:
        return f"The AI service is busy or has a problem (error {status}). Try again in a few minutes."
    code = f"error {status}" if status else type(exc).__name__
    return f"The AI service could not process the request ({code}). If it happens again, check the app's log."


class AnthropicLLM:
    """Real provider. Structured output via strict tool use.

    The Pydantic schema becomes the tool's ``input_schema``, so the answer arrives as JSON
    arguments rather than free text. ``strict`` makes the API enforce that schema.
    ``tool_choice`` stays ``auto`` because Claude Sonnet 5.5 rejects forced tool use, so the
    prompts tell the model to call the tool, and a reply without a call is an error here.
    We still validate with Pydantic: the API constrains the model, it does not replace
    our own check (decision 5).

    The application selects this adapter with ``LLM_PROVIDER=anthropic``.
    Fixture mode remains independently selectable for offline tests and demos.
    """

    def __init__(self, api_key: str, model: str = DEFAULT_ANTHROPIC_MODEL, max_tokens: int = MAX_TOKENS):
        try:
            import anthropic  # lazy: the fake provider must work without the SDK installed
        except ImportError as exc:
            raise LLMConfigError("Install the SDK: pip install anthropic") from exc
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(
            api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES
        )
        self.model_name = model
        self._max_tokens = max_tokens

    def _strict_schema(self, schema: type[BaseModel]) -> dict:
        """The schema in the form strict mode accepts, with every field required.

        ``transform_schema`` moves limits the API cannot enforce (e.g. minLength) into the
        descriptions; Pydantic still enforces them. Fields with a default would be optional, and
        in live runs the model then left ``marketing_evidence`` out of every finding.
        """
        result = self._anthropic.transform_schema(schema)
        for part in (result, *result.get("$defs", {}).values()):
            if "properties" in part:
                part["required"] = list(part["properties"])
        return result

    def generate(self, *, system: str, user: str, schema: type[T]) -> T:
        tool_name = f"return_{schema.__name__}"
        started = time.monotonic()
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
                        "strict": True,
                        "input_schema": self._strict_schema(schema),
                    }
                ],
                tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            )
        except self._anthropic.APIError as exc:
            logger.warning(
                "llm_call schema=%s model=%s error=%s status=%s request_id=%s seconds=%.1f",
                schema.__name__, self.model_name, type(exc).__name__,
                getattr(exc, "status_code", None), getattr(exc, "request_id", None),
                time.monotonic() - started,
            )
            raise LLMCallError(_call_error_message(self._anthropic, exc)) from exc

        # Metadata only: never the prompt, the copy, the reply or the key.
        usage = getattr(response, "usage", None)
        logger.info(
            "llm_call schema=%s model=%s stop=%s input_tokens=%s output_tokens=%s seconds=%.1f",
            schema.__name__,
            self.model_name,
            response.stop_reason,
            getattr(usage, "input_tokens", None),
            getattr(usage, "output_tokens", None),
            time.monotonic() - started,
        )

        # Checked first: a truncated reply may also lack a tool call, and this is the real cause.
        if response.stop_reason == "max_tokens":
            raise LLMOutputError("The AI's reply was too long and was cut off (truncated). Try again.")
        if response.stop_reason == "refusal":
            raise LLMOutputError("The AI service declined to process this text. Review the text before trying again.")
        block = next((b for b in response.content if b.type == "tool_use"), None)
        if block is None:
            raise LLMOutputError("The AI replied without a structured result. Try again.")
        try:
            return schema.model_validate(block.input)
        except ValidationError as exc:
            # Field names and error types only: the values could contain the copy.
            problems = [f"{'.'.join(map(str, e['loc']))}:{e['type']}" for e in exc.errors()[:5]]
            logger.warning("llm_output schema=%s invalid=%s", schema.__name__, problems)
            raise LLMOutputError("The AI's reply was not in the expected format. Try again.") from exc


# Anthropic is the live provider; fake replays fixtures for offline tests/demos.
SUPPORTED_PROVIDERS = ("fake", "anthropic")


def get_client(env: Mapping[str, str] | None = None) -> LLMClient:
    """Build the client named by LLM_PROVIDER (default: fake)."""
    env = os.environ if env is None else env
    provider = env.get("LLM_PROVIDER", "fake").strip().lower()

    if provider == "fake":
        return FakeLLM.from_dir()

    if provider == "anthropic":
        if env.get("ANTHROPIC_API_KEY", "").strip() in ("", PLACEHOLDER_KEY):
            raise LLMConfigError("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set")
        model = env.get("ANTHROPIC_MODEL") or DEFAULT_ANTHROPIC_MODEL
        return AnthropicLLM(api_key=env["ANTHROPIC_API_KEY"], model=model)

    if provider == "openai":
        raise LLMConfigError("The openai adapter is not implemented; use anthropic or fake")

    raise LLMConfigError(
        f"Unknown LLM_PROVIDER {provider!r}; supported: {', '.join(SUPPORTED_PROVIDERS)}"
    )
