"""Diagnostics: environment, vLLM serving endpoint, DeepAgents CLI, and chat model backend.

Usage: uv run python doctor.py
"""

from __future__ import annotations

import asyncio
import os
import sys

from langchain_core.messages import HumanMessage

from pilot_kit.deepagents_config import DEFAULT_CONFIG_PATH, find_dcode_binary
from pilot_kit.env import env_is_set, load_env
from pilot_kit.llm import (
    PROVIDERS,
    chatgpt_recovery_hint,
    chatgpt_signed_in,
    chatgpt_store_path,
    make_chat_model,
    model_name,
    provider_name,
)
from pilot_kit.retry import with_retries
from pilot_kit.vllm_gateway import HttpVLLMGateway, vllm_base_url, vllm_model_name

load_env()
# Keep LangSmith out of diagnostics runs.
os.environ["LANGSMITH_TRACING"] = "false"

PASS, FAIL, SKIP = "  [PASS]", "  [FAIL]", "  [SKIP]"
SEP = "-" * 52


def section(title: str) -> None:
    print(f"\n{SEP}\n {title}\n{SEP}")


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"{PASS if ok else FAIL} {label}" + (f"\n         {detail}" if detail else ""))
    return ok


def skip(label: str, why: str) -> None:
    print(f"{SKIP} {label}\n         {why}")


def env_section(provider: str) -> bool:
    section("1. Environment")
    ok = check(
        f"LLM_PROVIDER is one of {PROVIDERS}",
        provider in PROVIDERS,
        f"value: {provider}" + ("" if os.getenv("LLM_PROVIDER") else " (auto: first configured)"),
    )
    if provider == "vllm":
        base_url = os.getenv("VLLM_BASE_URL") or vllm_base_url()
        ok &= check("VLLM_BASE_URL configured", bool(base_url), base_url)
    elif provider == "openai":
        signed_in = chatgpt_signed_in()
        ok &= check(
            "Signed in to ChatGPT (no OPENAI_API_KEY needed)",
            signed_in,
            str(chatgpt_store_path()) if signed_in else chatgpt_recovery_hint(),
        )
    elif provider == "nim":
        hosted = env_is_set("NVIDIA_API_KEY")
        self_hosted = bool(os.getenv("NVIDIA_BASE_URL"))
        ok &= check(
            "NVIDIA_API_KEY (hosted catalog) or NVIDIA_BASE_URL (self-hosted NIM)",
            hosted or self_hosted,
            "hosted: key set" if hosted else f"self-hosted: {os.getenv('NVIDIA_BASE_URL')}",
        )
    check("LLM_MODEL", True, model_name(provider) if provider in PROVIDERS else "n/a")
    return ok


def product_section() -> bool:
    """Check vLLM server health and LangChain DeepAgents CLI (`dcode`) readiness."""
    section("2. vLLM & DeepAgents CLI")
    dcode_path = find_dcode_binary()
    if dcode_path:
        check("DeepAgents CLI (dcode) binary", True, dcode_path)
    else:
        skip("DeepAgents CLI (dcode) binary", "not installed (pip install deepagents-code)")

    if DEFAULT_CONFIG_PATH.is_file():
        check("DeepAgents config", True, str(DEFAULT_CONFIG_PATH))
    else:
        skip(
            "DeepAgents config",
            f"missing ({DEFAULT_CONFIG_PATH}); run case02_deepagents_harness --write-config",
        )

    if not os.getenv("VLLM_BASE_URL"):
        skip("vLLM /health probe", "VLLM_BASE_URL is not set")
        return True

    gateway = HttpVLLMGateway(base_url=vllm_base_url(), default_model=vllm_model_name())
    healthy = gateway.health()
    if not healthy:
        return check("vLLM /health probe", False, f"unreachable at {gateway.base_url}")

    try:
        models = gateway.list_models()
    except Exception as exc:  # noqa: BLE001 - diagnostics report every failure kind
        return check("vLLM /v1/models", False, f"{type(exc).__name__}: {exc}")
    return check("vLLM /health & /v1/models", True, f"models: {', '.join(models) or '(empty)'}")


def llm_section(provider: str) -> bool:
    section("3. Chat model backend")
    if provider not in PROVIDERS:
        skip("Basic inference", "invalid LLM_PROVIDER")
        return True
    if provider == "vllm" and not os.getenv("VLLM_BASE_URL"):
        skip("Basic inference", "VLLM_BASE_URL is not set")
        return True
    if provider == "openai" and not chatgpt_signed_in():
        skip("Basic inference", "not signed in to ChatGPT")
        return True
    if provider == "nim" and not (env_is_set("NVIDIA_API_KEY") or os.getenv("NVIDIA_BASE_URL")):
        skip("Basic inference", "no NVIDIA_API_KEY or NVIDIA_BASE_URL")
        return True
    try:
        chat = make_chat_model()  # built once, outside the retry: a bad setup will not fix itself
        reply = asyncio.run(
            with_retries(lambda: chat.ainvoke([HumanMessage("Reply with the single word: ok")]))
        )
    except Exception as exc:  # noqa: BLE001 - diagnostics report every failure kind
        return check("Basic inference", False, f"{type(exc).__name__}: {exc}")
    return check("Basic inference", bool(reply.text), f"reply: {reply.text.strip()[:60]!r}")


def main() -> int:
    provider = provider_name()
    results = [env_section(provider), product_section(), llm_section(provider)]
    print(f"\n{SEP}\n {'All checks passed' if all(results) else 'Some checks failed'}\n{SEP}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
