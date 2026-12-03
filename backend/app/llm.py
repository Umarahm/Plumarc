"""The model registry: local and hosted models behind one OpenAI-compatible call.

A route picks the eligible models; they are tried in order, skipping any whose
circuit is open or whose daily quota is used up. Nothing here knows what a
provider charges: a key with credits behind it can spend them.
"""

import logging
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("plumarc.llm")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
OPENROUTER_URL = "https://openrouter.ai/api/v1"
NVIDIA_URL = "https://integrate.api.nvidia.com/v1"
HF_URL = "https://router.huggingface.co/v1"
MAX_TOKENS = 2048
TIMEOUT_SECONDS = 14  # per hosted request
# Longer: it may have to load first (24 s measured for a full prompt on a 4 GB GPU).
# Keep it under BUDGET_SECONDS so a hosted model can still take over.
OLLAMA_TIMEOUT_SECONDS = 38
LOCAL_HOSTS = {"localhost", "127.0.0.1", "host.docker.internal"}
# No further provider is tried after this, to stay inside the frontend's 60 seconds.
BUDGET_SECONDS = 40
# Circuit breaker: after this many failures in a row, or one rate limit, a model
# is left alone for a while. One request then tests it again.
FAILURES_TO_OPEN = 3
COOLDOWN_SECONDS = 60
LONGEST_COOLDOWN_SECONDS = 3600
GROQ_HOST = "api.groq.com"
GROQ_STRONG_MODEL = "openai/gpt-oss-120b"

Tier = Literal["standard", "strong"]


class LLMSettings(BaseSettings):
    """Without a key or a local model, answering is off and nothing leaves the server."""

    model_config = SettingsConfigDict(env_file=".env.local", extra="ignore")

    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "openai/gpt-oss-20b"
    # For questions that compare documents. Groq defaults to its larger model.
    llm_strong_model: str | None = None
    # Requests a day before the model is skipped; 0 is no limit. Groq defaults to 1000.
    llm_daily_limit: int | None = Field(None, ge=0)
    # A model served by Ollama on this machine. Naming one makes it the first choice.
    ollama_model: str | None = None
    ollama_url: str = "http://localhost:11434/v1"
    ollama_strong_model: str | None = None
    # Optional fallbacks, used in this order when the provider above fails.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_strong_model: str | None = "gemini-3.8-flash"
    openrouter_api_key: SecretStr | None = None
    openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"  # keep a ":free" model
    openrouter_daily_limit: int = Field(50, ge=0)
    nvidia_api_key: SecretStr | None = None
    nvidia_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    # Not HF_TOKEN: a token meant for model downloads must not start sending text out.
    hf_api_key: SecretStr | None = None
    hf_model: str = "openai/gpt-oss-20b:deepinfra"  # the suffix picks the host
    # Restricted documents stay on the server unless this is turned on.
    llm_allow_restricted: bool = False

    @field_validator("llm_base_url", "ollama_url")
    @classmethod
    def encrypted(cls, url: str) -> str:
        # The host is compared whole: "http://localhost.example.com" is not local.
        parts = urlsplit(url)
        if not (
            parts.scheme == "https" or parts.scheme == "http" and parts.hostname in LOCAL_HOSTS
        ):
            raise ValueError("model URLs must use https unless they point to this machine")
        return url.rstrip("/")

    @field_validator("ollama_model", "ollama_strong_model")
    @classmethod
    def stays_local(cls, model: str | None) -> str | None:
        # Ollama forwards "cloud" tags to its own servers.
        if model and model.rsplit(":", 1)[-1].endswith("cloud"):
            raise ValueError("Ollama models must be local ones, not cloud ones")
        return model


class ModelUnavailable(Exception):
    def __init__(self, retry_after: float | None = None) -> None:
        super().__init__()
        # Set when the provider said it is rate limited: seconds to leave it alone.
        self.retry_after = retry_after


def _retry_after(response: httpx.Response) -> float:
    try:
        seconds = float(response.headers.get("retry-after", ""))
    except ValueError:
        return COOLDOWN_SECONDS
    if not seconds >= 1:  # also catches "nan"
        return 1
    return min(seconds, LONGEST_COOLDOWN_SECONDS)


@dataclass(frozen=True)
class Call:
    """One request to a provider, for usage records. No text from it is kept."""

    provider: str
    model: str
    succeeded: bool
    duration_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


def _count(usage: object, name: str) -> int | None:
    value = usage.get(name) if isinstance(usage, dict) else None
    return value if isinstance(value, int) and value >= 0 else None


class ChatModel:
    """One registry entry, with the health and usage the router looks at."""

    def __init__(
        self,
        base_url: str,
        key: SecretStr,
        model: str,
        options: dict,
        client: httpx.Client,
        timeout: float = TIMEOUT_SECONDS,
        *,
        tier: Tier = "standard",
        daily_limit: int = 0,
    ) -> None:
        self.model = model
        self.provider = urlsplit(base_url).hostname or ""
        self.local = self.provider in LOCAL_HOSTS  # nothing leaves this machine
        self.tier = tier
        self.daily_limit = daily_limit
        self._timeout = timeout
        self._url = f"{base_url}/chat/completions"
        self._key = key
        self._options = options  # request fields that differ between providers
        self._client = client
        # shortcut: health and counts live in this process and reset on restart; the
        # provider's own limits still apply. Share them once there are several workers.
        self.failures = 0
        self.open_until = 0.0
        self._day: date | None = None
        self.used_today = 0

    def take(self, now: float, today: date) -> bool:
        """Count one request against today's quota, or refuse it."""
        if today != self._day:
            self._day, self.used_today = today, 0
        if now < self.open_until or (self.daily_limit and self.used_today >= self.daily_limit):
            return False
        self.used_today += 1
        return True

    def succeeded(self) -> None:
        self.failures, self.open_until = 0, 0.0

    def failed(self, now: float, retry_after: float | None) -> None:
        self.failures += 1
        if retry_after is not None or self.failures >= FAILURES_TO_OPEN:
            self.open_until = now + (retry_after or COOLDOWN_SECONDS)

    def complete(
        self, system: str, user: str, schema: dict, calls: list[Call] | None = None
    ) -> str:
        """Return the reply text, constrained to the JSON schema. Appends to `calls`."""
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
            **self._options,
        }
        started, usage, succeeded = time.monotonic(), None, False
        try:
            response = self._client.post(
                self._url,
                json=body,
                headers={"Authorization": f"Bearer {self._key.get_secret_value()}"},
                timeout=self._timeout,
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
            usage, succeeded = payload.get("usage"), True
        except httpx.HTTPStatusError as error:
            # The status only: error bodies can repeat the prompt.
            status = error.response.status_code
            log.warning("Request to %s failed with status %s", self.model, status)
            limited = _retry_after(error.response) if status == 429 else None
            raise ModelUnavailable(limited) from None
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            log.warning("Request to %s failed: %s", self.model, type(error).__name__)
            raise ModelUnavailable from None
        finally:
            if calls is not None:
                calls.append(
                    Call(
                        self.provider,
                        self.model,
                        succeeded,
                        round((time.monotonic() - started) * 1000),
                        _count(usage, "prompt_tokens"),
                        _count(usage, "completion_tokens"),
                    )
                )
        return content or ""


class ModelChain:
    """The first eligible model that replies. Answer checks apply to all of them."""

    def __init__(
        self,
        models: list[ChatModel],
        clock=time.monotonic,
        today=lambda: datetime.now(UTC).date(),
    ) -> None:
        self.models = models
        self._clock = clock
        self._today = today

    @property
    def has_local(self) -> bool:
        return any(model.local for model in self.models)

    def route(self, tier: Tier, local_only: bool = False) -> "ModelChain":
        """The models a request may use, best first. Health and counts stay shared.

        Standard requests leave the stronger models alone to save their quota.
        """
        eligible = [m for m in self.models if m.local or not local_only]
        chosen = [m for m in eligible if m.tier == "standard"]
        if tier == "strong":
            chosen = [m for m in eligible if m.tier == "strong"] + chosen
        return ModelChain(chosen, self._clock, self._today)

    def complete(
        self, system: str, user: str, schema: dict, calls: list[Call] | None = None
    ) -> str:
        started = self._clock()
        for model in self.models:
            now = self._clock()
            if now - started >= BUDGET_SECONDS:
                break
            if not model.take(now, self._today()):
                continue
            try:
                reply = model.complete(system, user, schema, calls)
            except ModelUnavailable as error:
                model.failed(self._clock(), error.retry_after)
                continue
            model.succeeded()
            return reply
        raise ModelUnavailable


def build_chain(settings: LLMSettings, client: httpx.Client | None = None) -> ModelChain | None:
    """The local model if one is named, then every provider with a key. None if neither."""

    def first(model: str) -> dict:
        options = {"max_completion_tokens": MAX_TOKENS}
        return options | ({"reasoning_effort": "low"} if "gpt-oss" in model else {})

    # NVIDIA streams unless told not to.
    nvidia = {"max_tokens": MAX_TOKENS, "reasoning_effort": "none", "stream": False}
    huggingface = {"max_tokens": MAX_TOKENS}
    if "gpt-oss" in settings.hf_model:
        huggingface["reasoning_effort"] = "low"
    gemini = {"max_tokens": MAX_TOKENS}
    openrouter = {
        "max_tokens": MAX_TOKENS,
        "reasoning": {"effort": "low"},
        # Only route to hosts that honour every field, including the JSON schema.
        "provider": {"require_parameters": True},
    }
    # Thinking is switched off to save time and context. Ollama ignores the key.
    ollama = {"max_tokens": MAX_TOKENS, "reasoning_effort": "none"}

    on_groq = urlsplit(settings.llm_base_url).hostname == GROQ_HOST
    strong = settings.llm_strong_model or (GROQ_STRONG_MODEL if on_groq else None)
    limit = settings.llm_daily_limit
    limit = (1000 if on_groq else 0) if limit is None else limit
    local_key = SecretStr("ollama")

    # (key, address, model, tier, request options, requests a day, timeout)
    registry = [
        (local_key, settings.ollama_url, settings.ollama_model, "standard", ollama, 0),
        (local_key, settings.ollama_url, settings.ollama_strong_model, "strong", ollama, 0),
        (
            settings.llm_api_key,
            settings.llm_base_url,
            settings.llm_model,
            "standard",
            first(settings.llm_model),
            limit,
        ),
        (settings.llm_api_key, settings.llm_base_url, strong, "strong", first(strong or ""), limit),
        (settings.gemini_api_key, GEMINI_URL, settings.gemini_model, "standard", gemini, 0),
        (settings.gemini_api_key, GEMINI_URL, settings.gemini_strong_model, "strong", gemini, 0),
        (
            settings.openrouter_api_key,
            OPENROUTER_URL,
            settings.openrouter_model,
            "standard",
            openrouter,
            settings.openrouter_daily_limit,
        ),
        (settings.nvidia_api_key, NVIDIA_URL, settings.nvidia_model, "standard", nvidia, 0),
        (settings.hf_api_key, HF_URL, settings.hf_model, "standard", huggingface, 0),
    ]
    client = client or httpx.Client()
    models = [
        ChatModel(
            url,
            key,
            model,
            options,
            client,
            OLLAMA_TIMEOUT_SECONDS if key is local_key else TIMEOUT_SECONDS,
            tier=tier,
            daily_limit=daily,
        )
        for key, url, model, tier, options, daily in registry
        if key and model
    ]
    return ModelChain(models) if models else None


@lru_cache
def get_llm_settings() -> LLMSettings:
    return LLMSettings()


@lru_cache
def get_model() -> ModelChain | None:
    return build_chain(get_llm_settings())
