"""Offline contract smoke tests for the vendor SDKs used by this template.

These catch breaking constructor, signature, or private-helper changes when Dependabot
bumps `langchain-nvidia-ai-endpoints`, `langchain-openai`, or `openai`, without making
any network calls.
"""

from __future__ import annotations

import inspect

import openai
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from langchain_openai.chat_models.codex import _ChatOpenAICodex
from langchain_openai.chatgpt_oauth import login_chatgpt, login_chatgpt_device


def test_chat_nvidia_accepts_factory_kwargs_and_instantiates():
    model = ChatNVIDIA(
        model="nvidia/nemotron-3.5-lightning-30b-a3b",
        timeout=30.0,
        api_key="nvapi-contract-test",
        base_url="http://127.0.0.1:8000/v1",
        model_kwargs={"chat_template_kwargs": {"enable_thinking": False}},
    )
    assert model.model == "nvidia/nemotron-3.5-lightning-30b-a3b"


def test_codex_model_exposes_expected_fields_and_header_helpers():
    fields = set(_ChatOpenAICodex.model_fields)
    assert {"model", "timeout", "max_retries"} <= fields or {"model_name", "max_retries"} <= fields
    assert callable(getattr(_ChatOpenAICodex, "_codex_headers_sync", None))


def test_chatgpt_oauth_helpers_have_expected_signatures():
    browser_params = inspect.signature(login_chatgpt).parameters
    assert "timeout" in browser_params
    device_params = inspect.signature(login_chatgpt_device).parameters
    required = [
        p
        for p in device_params.values()
        if p.default is inspect.Parameter.empty
        and p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    assert required == []


def test_openai_exception_types_exist():
    for name in (
        "AuthenticationError",
        "APITimeoutError",
        "APIConnectionError",
        "RateLimitError",
        "InternalServerError",
    ):
        assert issubclass(getattr(openai, name), Exception)
