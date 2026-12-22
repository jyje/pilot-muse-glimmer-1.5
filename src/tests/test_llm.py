import json
from typing import cast

import pytest

from pilot_kit import llm
from pilot_kit.llm import chatgpt_signed_in as real_chatgpt_signed_in


class Recorder:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


def kwargs_of(model) -> dict:
    """The factory returns a chat model type; the tests replace it with `Recorder`."""
    return cast(Recorder, model).kwargs


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in (
        "LLM_PROVIDER",
        "LLM_MODEL",
        "LLM_TIMEOUT",
        "LLM_ENABLE_THINKING",
        "VLLM_BASE_URL",
        "VLLM_API_KEY",
        "VLLM_MODEL",
        "NVIDIA_API_KEY",
        "NVIDIA_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "load_env", lambda: None)
    monkeypatch.setattr(llm, "chatgpt_signed_in", lambda: False)
    monkeypatch.setattr(llm, "ChatNVIDIA", Recorder)
    monkeypatch.setattr(llm, "ChatOpenAI", Recorder)


def test_provider_priority_order_is_vllm_openai_then_nim():
    assert llm.PROVIDERS == ("vllm", "openai", "nim")


def test_auto_provider_prefers_vllm_chatgpt_then_nim(monkeypatch):
    assert llm.auto_provider() == "nim"
    monkeypatch.setattr(llm, "chatgpt_signed_in", lambda: True)
    assert llm.auto_provider() == "openai"
    monkeypatch.setenv("VLLM_BASE_URL", "http://127.0.0.1:8000/v1")
    assert llm.auto_provider() == "vllm"


def test_vllm_passes_base_url_model_timeout_and_zero_retries(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "vllm")
    monkeypatch.setenv("VLLM_BASE_URL", "http://127.0.0.1:8000/v1")
    monkeypatch.setenv("VLLM_API_KEY", "not-needed")
    kwargs = kwargs_of(llm.make_chat_model())
    assert kwargs["model"] == "meta-models/Muse-Glimmer-1.5-30B"
    assert kwargs["base_url"] == "http://127.0.0.1:8000/v1"
    assert kwargs["timeout"] == 180.0
    assert kwargs["max_retries"] == 0


def test_explicit_provider_beats_the_automatic_choice(monkeypatch):
    monkeypatch.setattr(llm, "chatgpt_signed_in", lambda: True)
    monkeypatch.setenv("LLM_PROVIDER", "nim")
    assert llm.provider_name() == "nim"


def test_empty_provider_falls_back_to_the_automatic_choice(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "")
    assert llm.provider_name() == "nim"


def test_nim_passes_key_base_url_timeout_and_default_model(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "nim")
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("NVIDIA_BASE_URL", "http://0.0.0.0:8000/v1")
    assert kwargs_of(llm.make_chat_model()) == {
        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "timeout": 180.0,
        "api_key": "nvapi-test",
        "base_url": "http://0.0.0.0:8000/v1",
    }


def test_a_placeholder_nvidia_key_is_not_sent(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-xxxxxxxxxxxxxxxxxxxxxxxxxxxx")
    assert "api_key" not in kwargs_of(llm.make_chat_model(provider="nim"))


def test_model_and_timeout_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "qwen/qwen3-8b")
    monkeypatch.setenv("LLM_TIMEOUT", "30")
    kwargs = kwargs_of(llm.make_chat_model(provider="nim"))
    assert kwargs["model"] == "qwen/qwen3-8b"
    assert kwargs["timeout"] == 30.0


def test_thinking_off_is_sent_to_nim_only_when_set(monkeypatch):
    assert "model_kwargs" not in kwargs_of(llm.make_chat_model(provider="nim"))
    monkeypatch.setenv("LLM_ENABLE_THINKING", "true")
    assert kwargs_of(llm.make_chat_model(provider="nim"))["model_kwargs"] == {
        "chat_template_kwargs": {"enable_thinking": True}
    }
    monkeypatch.setenv("LLM_ENABLE_THINKING", "false")
    assert kwargs_of(llm.make_chat_model(provider="nim"))["model_kwargs"] == {
        "chat_template_kwargs": {"enable_thinking": False}
    }


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        llm.make_chat_model()
    assert llm.model_name("ollama") == ""


def test_openai_requires_a_chatgpt_sign_in():
    with pytest.raises(RuntimeError, match="chatgpt_login"):
        llm.make_chat_model(provider="openai")


def test_openai_uses_the_codex_oauth_model_without_an_api_key(monkeypatch):
    from langchain_openai.chat_models import codex

    monkeypatch.setattr(llm, "chatgpt_signed_in", lambda: True)
    monkeypatch.setattr(codex, "_ChatOpenAICodex", Recorder)
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-be-used")
    assert kwargs_of(llm.make_chat_model(provider="openai")) == {
        "model": "gpt-5.5",
        "timeout": 180.0,
        "max_retries": 0,
    }


VALID_STORE = {
    "access_token": "secret-access",
    "refresh_token": "secret-refresh",
    "expires_at": "2030-01-01T00:00:00+00:00",
    "account_id": None,
}


@pytest.fixture
def store(tmp_path, monkeypatch):
    token = tmp_path / "chatgpt-auth.json"
    monkeypatch.setattr(llm, "chatgpt_store_path", lambda: token)
    return token


def test_a_missing_or_empty_token_file_is_not_a_sign_in(store):
    assert llm.chatgpt_store_status() == "missing"
    store.write_text("")
    assert llm.chatgpt_store_status() == "empty"
    store.write_text("  \n")
    assert llm.chatgpt_store_status() == "empty"
    assert real_chatgpt_signed_in() is False


@pytest.mark.parametrize("text", ["{not json", '["a"]', '"a string"', "null", '{"access_token": '])
def test_a_malformed_token_file_is_not_a_sign_in(store, text):
    store.write_text(text)
    assert llm.chatgpt_store_status() == "malformed"
    assert real_chatgpt_signed_in() is False


def test_an_unreadable_token_file_is_reported_as_malformed(store):
    store.write_bytes(b"\xff\xfe\x00\x80")
    assert llm.chatgpt_store_status() == "malformed"
    assert real_chatgpt_signed_in() is False


@pytest.mark.parametrize(
    "patch",
    [
        {},
        {"access_token": ""},
        {"access_token": None},
        {"refresh_token": 5},
        {"expires_at": None},
        {"expires_at": True},
        {"expires_at": "not-a-date"},
        {"expires_at": ""},
        {"expires_at": 1e30},
        {"expires_at": float("nan")},
        {"expires_at": float("inf")},
    ],
)
def test_a_structurally_incomplete_store_is_rejected(store, patch):
    data = {**VALID_STORE, **patch} if patch else {}
    store.write_text(json.dumps(data))  # NaN and inf serialize as bare tokens Python reads back
    assert llm.chatgpt_store_status() == "incomplete"
    assert real_chatgpt_signed_in() is False


@pytest.mark.parametrize("expires_at", ["2030-01-01T00:00:00+00:00", 1893456000, 1893456000.5])
def test_a_valid_store_is_accepted(store, expires_at):
    store.write_text(json.dumps({**VALID_STORE, "expires_at": expires_at}))
    assert llm.chatgpt_store_status() == "ok"
    assert real_chatgpt_signed_in() is True


@pytest.mark.parametrize("expires_at", ["not-a-date", 1e30])
def test_an_unparseable_expiry_falls_back_to_nim_in_auto_mode(store, monkeypatch, expires_at):
    monkeypatch.setattr(llm, "chatgpt_signed_in", real_chatgpt_signed_in)
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    store.write_text(json.dumps({**VALID_STORE, "expires_at": expires_at}))
    assert llm.provider_name() == "nim"


def test_a_corrupt_store_falls_back_to_nim_in_auto_mode(store, monkeypatch):
    monkeypatch.setattr(llm, "chatgpt_signed_in", real_chatgpt_signed_in)
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    store.write_text("{truncated")
    assert llm.provider_name() == "nim"
    store.write_text(json.dumps(VALID_STORE))
    assert llm.provider_name() == "openai"


def test_the_error_and_hint_explain_the_problem_without_token_values(store):
    store.write_text(json.dumps({**VALID_STORE, "refresh_token": ""}))
    with pytest.raises(RuntimeError, match="chatgpt_login") as caught:
        llm.make_chat_model(provider="openai")
    text = f"{caught.value} {llm.chatgpt_recovery_hint()}"
    assert "refresh token" in text
    assert "secret-access" not in text
    store.write_text(json.dumps(VALID_STORE))
    assert llm.chatgpt_recovery_hint().startswith("Run:")


def test_chatgpt_models_are_reduced_to_id_name_and_visibility():
    from pilot_kit.chatgpt_models import parse_models

    payload = {
        "models": [
            {"slug": "model-a", "display_name": "Model A", "visibility": "list", "extra": 1},
            {"id": "model-b"},
            "not a dict",
        ]
    }
    assert parse_models(payload) == [
        {"id": "model-a", "name": "Model A", "visibility": "list"},
        {"id": "model-b", "name": "", "visibility": ""},
    ]
