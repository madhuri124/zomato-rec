"""LLM client interface and Groq (OpenAI-compatible) implementation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from zomato_rec.config import (
    GROQ_BASE_URL,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_PROVIDER,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
    get_llm_api_key,
)


class LLMError(RuntimeError):
    """Raised when the LLM call cannot complete successfully."""


class LLMClient(ABC):
    """Provider-agnostic completion interface."""

    model: str

    @abstractmethod
    def complete(self, system: str, user: str) -> str:
        """Return assistant text for a system + user message pair."""


class GroqLLMClient(LLMClient):
    """Groq Chat Completions via the OpenAI-compatible API."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
        max_tokens: int | None = None,
    ) -> None:
        key = api_key if api_key is not None else get_llm_api_key()
        if not key:
            raise LLMError(
                "Missing Groq API key. Set GROQ_API_KEY (or LLM_API_KEY) in .env"
            )

        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "The openai package is required for Groq. Run: pip install openai"
            ) from exc

        self.model = model or LLM_MODEL
        self.temperature = LLM_TEMPERATURE if temperature is None else temperature
        self.timeout_seconds = (
            LLM_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
        )
        self.max_tokens = LLM_MAX_TOKENS if max_tokens is None else max_tokens
        self._client = OpenAI(
            api_key=key,
            base_url=base_url or GROQ_BASE_URL,
            timeout=self.timeout_seconds,
        )

    def complete(self, system: str, user: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
        except Exception as exc:  # noqa: BLE001 — normalize provider errors
            raise LLMError(f"Groq request failed: {exc}") from exc

        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise LLMError("Groq returned an unexpected response shape") from exc

        if content is None or not str(content).strip():
            raise LLMError("Groq returned empty content")
        return str(content).strip()


def create_llm_client(**kwargs: Any) -> LLMClient:
    """Factory: default provider is groq; swappable later."""
    provider = (kwargs.pop("provider", None) or LLM_PROVIDER).strip().lower()
    if provider in {"groq", "openai_compatible"}:
        return GroqLLMClient(**kwargs)
    raise LLMError(
        f"Unsupported LLM_PROVIDER={provider!r}. Supported: groq"
    )
