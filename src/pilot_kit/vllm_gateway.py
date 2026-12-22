"""Protocol-typed gateway for an OpenAI-compatible vLLM endpoint.

Tests inject a fake implementing `VLLMGateway` so all verification runs offline without a GPU.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from openai import AsyncOpenAI, OpenAI

from pilot_kit.env import load_env

DEFAULT_VLLM_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_VLLM_API_KEY = "not-needed"
DEFAULT_VLLM_MODEL = "meta-models/Muse-Glimmer-1.5-30B"


@dataclass(frozen=True)
class VLLMResponse:
    """Normalized chat completion payload including optional reasoning and tool calls."""

    model: str
    content: str
    reasoning_content: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    finish_reason: str | None = None


class VLLMGateway(Protocol):
    """Boundary around a live vLLM OpenAI-compatible server."""

    def health(self) -> bool: ...

    async def ahealth(self) -> bool: ...

    def list_models(self) -> list[str]: ...

    async def alist_models(self) -> list[str]: ...

    def ask(
        self,
        prompt: str,
        *,
        model: str | None = None,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> VLLMResponse: ...

    async def aask(
        self,
        prompt: str,
        *,
        model: str | None = None,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> VLLMResponse: ...


def vllm_base_url() -> str:
    """Configured vLLM OpenAI-compatible base URL (always without trailing slash)."""
    load_env()
    return (os.getenv("VLLM_BASE_URL") or DEFAULT_VLLM_BASE_URL).strip().rstrip("/")


def vllm_api_key() -> str:
    """API key sent to vLLM (local servers usually accept any non-empty placeholder)."""
    load_env()
    return (os.getenv("VLLM_API_KEY") or DEFAULT_VLLM_API_KEY).strip()


def vllm_model_name() -> str:
    """Default served model identifier."""
    load_env()
    return (os.getenv("VLLM_MODEL") or DEFAULT_VLLM_MODEL).strip()


def health_url_from_base(base_url: str) -> str:
    """Derive `/health` from an OpenAI-compatible `/v1` base URL."""
    stripped = base_url.rstrip("/")
    if stripped.endswith("/v1"):
        stripped = stripped[:-3]
    return f"{stripped}/health"


def _build_messages(prompt: str, system: str | None) -> list[dict[str, str]]:
    if not prompt.strip():
        raise ValueError("Prompt must not be empty.")
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    return messages


def _parse_completion(completion: Any) -> VLLMResponse:
    choice = completion.choices[0]
    message = choice.message
    reasoning = getattr(message, "reasoning_content", None)
    if reasoning is None:
        extra = getattr(message, "model_extra", None)
        if isinstance(extra, dict):
            raw_reasoning = extra.get("reasoning_content") or extra.get("reasoning")
            reasoning = raw_reasoning if isinstance(raw_reasoning, str) else None

    tool_calls: list[dict[str, Any]] = []
    for call in getattr(message, "tool_calls", None) or []:
        fn = getattr(call, "function", None)
        tool_calls.append(
            {
                "id": getattr(call, "id", ""),
                "name": getattr(fn, "name", "") if fn is not None else "",
                "arguments": getattr(fn, "arguments", "") if fn is not None else "",
            }
        )

    return VLLMResponse(
        model=getattr(completion, "model", ""),
        content=message.content or "",
        reasoning_content=reasoning,
        tool_calls=tool_calls,
        finish_reason=getattr(choice, "finish_reason", None),
    )


class HttpVLLMGateway:
    """Concrete vLLM gateway backed by `httpx` and `openai` with `max_retries=0`."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        default_model: str | None = None,
        timeout: float = 180.0,
    ) -> None:
        self.base_url = (base_url or vllm_base_url()).rstrip("/")
        self.api_key = api_key or vllm_api_key()
        self.default_model = default_model or vllm_model_name()
        self.timeout = timeout
        # max_retries=0: pilot_kit.retry.with_retries is the sole retry owner.
        self._sync_client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self.timeout,
            max_retries=0,
        )
        self._async_client = AsyncOpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self.timeout,
            max_retries=0,
        )

    def health(self) -> bool:
        try:
            response = httpx.get(health_url_from_base(self.base_url), timeout=5.0)
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    async def ahealth(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(health_url_from_base(self.base_url))
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    def list_models(self) -> list[str]:
        page = self._sync_client.models.list()
        return [item.id for item in page.data]

    async def alist_models(self) -> list[str]:
        page = await self._async_client.models.list()
        return [item.id for item in page.data]

    def ask(
        self,
        prompt: str,
        *,
        model: str | None = None,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> VLLMResponse:
        kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": _build_messages(prompt, system),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        completion = self._sync_client.chat.completions.create(**kwargs)
        return _parse_completion(completion)

    async def aask(
        self,
        prompt: str,
        *,
        model: str | None = None,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> VLLMResponse:
        kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": _build_messages(prompt, system),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        completion = await self._async_client.chat.completions.create(**kwargs)
        return _parse_completion(completion)
