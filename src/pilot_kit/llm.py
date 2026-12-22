"""Inference layer: one factory, three providers in priority order.

Pick where the chat model runs with `LLM_PROVIDER`:

1. `vllm`    Local or Colab OpenAI-compatible vLLM endpoint (`VLLM_BASE_URL`).
2. `openai`  ChatGPT subscription through Codex OAuth (`langchain-openai`, experimental). It does
             not use `OPENAI_API_KEY`. Sign in once with `python -m pilot_kit.chatgpt_login`.
3. `nim`     NVIDIA NIM through `langchain-nvidia-ai-endpoints` (hosted catalog or self-hosted).

With `LLM_PROVIDER` unset, the first configured provider wins, in that order.
"""

from __future__ import annotations

import json
import math
import os
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from langchain_openai import ChatOpenAI
from langchain_openai.chatgpt_oauth import DEFAULT_STORE_PATH
from pydantic import SecretStr

from pilot_kit.env import env_is_set, load_env
from pilot_kit.vllm_gateway import DEFAULT_VLLM_API_KEY, DEFAULT_VLLM_BASE_URL, DEFAULT_VLLM_MODEL

PROVIDERS = ("vllm", "openai", "nim")  # priority order

DEFAULT_MODELS = {
    "vllm": DEFAULT_VLLM_MODEL,
    "openai": "gpt-5.5",
    "nim": "nvidia/nemotron-3.5-lightning-30b-a3b",
}
# Hosted NIM and cold-start local vLLM calls can exceed the 60 s client default.
DEFAULT_TIMEOUT_SECONDS = 180.0


def chatgpt_store_path() -> Path:
    """Where `chatgpt_login` keeps the OAuth token. Deliberately not `~/.codex/auth.json`."""
    return DEFAULT_STORE_PATH


# Fields the OAuth helper needs to use or refresh a stored token. Values are never read out.
STORE_TOKEN_FIELDS = ("access_token", "refresh_token")

STORE_HINTS = {
    "missing": "no sign-in found",
    "empty": "the token file is empty",
    "malformed": "the token file is not valid JSON",
    "incomplete": "the token file lacks a usable access token, refresh token, or expiry",
}


def _usable_expiry(value: object) -> bool:
    """The helper reads `expires_at` as an ISO timestamp or as seconds since the epoch."""
    if isinstance(value, bool):
        return False
    try:
        if isinstance(value, str):
            datetime.fromisoformat(value)
            return True
        if isinstance(value, int | float) and math.isfinite(value):
            datetime.fromtimestamp(value, tz=UTC)
            return True
    except (ValueError, OverflowError, OSError):
        pass
    return False


def chatgpt_store_status() -> str:
    """`ok`, or why the stored sign-in is unusable: `missing`, `empty`, `malformed`, `incomplete`.

    Only the structure is checked, so no token value reaches an error message or a log.
    """
    path = chatgpt_store_path()
    if not path.is_file():
        return "missing"
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "malformed"
    if not raw.strip():
        return "empty"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "malformed"
    if not isinstance(data, dict):
        return "malformed"
    if not all(isinstance(data.get(f), str) and data[f].strip() for f in STORE_TOKEN_FIELDS):
        return "incomplete"
    return "ok" if _usable_expiry(data.get("expires_at")) else "incomplete"


def chatgpt_recovery_hint() -> str:
    """One line for a user whose ChatGPT sign-in is not usable. Safe to print."""
    status = chatgpt_store_status()
    why = STORE_HINTS.get(status)
    prefix = f"{why}. " if why else ""
    return prefix + "Run: uv run python -m pilot_kit.chatgpt_login"


def chatgpt_signed_in() -> bool:
    """A usable sign-in exists. It cannot see the usage limit: set LLM_PROVIDER if it is used up."""
    return chatgpt_store_status() == "ok"


def auto_provider() -> str:
    """First configured provider in priority order: vLLM, ChatGPT sign-in, then NVIDIA."""
    load_env()
    if os.getenv("VLLM_BASE_URL"):
        return "vllm"
    if chatgpt_signed_in():
        return "openai"
    return "nim"


def provider_name() -> str:
    load_env()
    return (os.getenv("LLM_PROVIDER") or auto_provider()).strip().lower()


def model_name(provider: str | None = None) -> str:
    provider = provider or provider_name()
    if provider == "vllm":
        return os.getenv("LLM_MODEL") or os.getenv("VLLM_MODEL") or DEFAULT_MODELS["vllm"]
    return os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(provider, "")


def timeout_seconds() -> float:
    return float(os.getenv("LLM_TIMEOUT") or DEFAULT_TIMEOUT_SECONDS)


def thinking_setting() -> bool | None:
    """`LLM_ENABLE_THINKING` true/false for reasoning models. Unset leaves the model default."""
    raw = (os.getenv("LLM_ENABLE_THINKING") or "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return None


def make_chat_model(*, provider: str | None = None, model: str | None = None) -> BaseChatModel:
    provider = (provider or provider_name()).strip().lower()
    if provider not in PROVIDERS:
        raise ValueError(f"LLM_PROVIDER must be one of {PROVIDERS}, got {provider!r}")
    model = model or model_name(provider)

    if provider == "vllm":
        base_url = (os.getenv("VLLM_BASE_URL") or DEFAULT_VLLM_BASE_URL).strip()
        api_key = (os.getenv("VLLM_API_KEY") or DEFAULT_VLLM_API_KEY).strip()
        # max_retries=0: pilot_kit.retry.with_retries is the only retry owner.
        return ChatOpenAI(
            model=model,
            base_url=base_url,
            api_key=SecretStr(api_key),
            timeout=timeout_seconds(),
            max_retries=0,
        )

    if provider == "openai":
        if not chatgpt_signed_in():
            raise RuntimeError(f"Not signed in to ChatGPT: {chatgpt_recovery_hint()}")
        # Experimental and private in langchain-openai: it may change without notice.
        from langchain_openai.chat_models.codex import _ChatOpenAICodex

        # max_retries=0: pilot_kit.retry.with_retries is the only retry owner (see that module).
        return _ChatOpenAICodex(model=model, timeout=timeout_seconds(), max_retries=0)

    kwargs: dict = {"model": model, "timeout": timeout_seconds()}
    if env_is_set("NVIDIA_API_KEY"):
        kwargs["api_key"] = os.environ["NVIDIA_API_KEY"]
    if base_url := os.getenv("NVIDIA_BASE_URL"):
        kwargs["base_url"] = base_url
    if (thinking := thinking_setting()) is not None:
        kwargs["model_kwargs"] = {"chat_template_kwargs": {"enable_thinking": thinking}}
    return ChatNVIDIA(**kwargs)
