"""Offline tests for the ChatGPT login and model-listing CLIs."""

from __future__ import annotations

import httpx
from langchain_openai.chat_models.codex import _ChatOpenAICodex

from pilot_kit import chatgpt_login, chatgpt_models


def test_chatgpt_login_uses_browser_flow_by_default(monkeypatch, capsys):
    calls: list[float] = []
    monkeypatch.setattr(chatgpt_login, "login_chatgpt", lambda *, timeout: calls.append(timeout))
    monkeypatch.setattr(
        chatgpt_login,
        "login_chatgpt_device",
        lambda: (_ for _ in ()).throw(AssertionError("device flow should not be called")),
    )
    assert chatgpt_login.main([]) == 0
    assert calls == [chatgpt_login.SIGN_IN_TIMEOUT_SECONDS]
    out = capsys.readouterr().out
    assert "experimental, unofficial" in out
    assert "Signed in." in out


def test_chatgpt_login_uses_device_flow_when_requested(monkeypatch, capsys):
    calls: list[bool] = []
    monkeypatch.setattr(
        chatgpt_login,
        "login_chatgpt",
        lambda *, timeout: (_ for _ in ()).throw(AssertionError("browser flow should not run")),
    )
    monkeypatch.setattr(chatgpt_login, "login_chatgpt_device", lambda: calls.append(True))
    assert chatgpt_login.main(["--device"]) == 0
    assert calls == [True]
    assert "Signed in." in capsys.readouterr().out


def test_list_models_sends_codex_headers_and_parses_payload(monkeypatch):
    class FakeTokenProvider:
        def get_access_token(self) -> str:
            return "fake-access-token"

    class FakeCodex(_ChatOpenAICodex):
        def __init__(self) -> None:
            object.__setattr__(self, "token_provider", FakeTokenProvider())

        def _codex_headers_sync(self) -> dict[str, str]:
            return {"chatgpt-account-id": "acct-test"}

    captured: dict = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "models": [
                    {"slug": "model-a", "display_name": "Model A", "visibility": "list"},
                    {"slug": "model-b", "display_name": "Model B", "visibility": "hide"},
                ]
            }

    def fake_get(url: str, *, params: dict, headers: dict, timeout: int):
        captured["url"] = url
        captured["params"] = params
        captured["headers"] = headers
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(chatgpt_models, "make_chat_model", lambda *, provider: FakeCodex())
    monkeypatch.setattr(httpx, "get", fake_get)

    items = chatgpt_models.list_models()
    assert items == [
        {"id": "model-a", "name": "Model A", "visibility": "list"},
        {"id": "model-b", "name": "Model B", "visibility": "hide"},
    ]
    assert captured["url"] == chatgpt_models.MODELS_URL
    assert captured["params"] == {"client_version": chatgpt_models.CLIENT_VERSION}
    assert captured["headers"]["Authorization"] == "Bearer fake-access-token"
    assert captured["headers"]["chatgpt-account-id"] == "acct-test"
    assert captured["headers"]["Accept"] == "application/json"


def test_chatgpt_models_main_reports_not_signed_in(monkeypatch, capsys):
    monkeypatch.setattr(chatgpt_models, "chatgpt_signed_in", lambda: False)
    assert chatgpt_models.main() == 1
    assert "chatgpt_login" in capsys.readouterr().out


def test_chatgpt_models_main_prints_visible_and_hidden_models(monkeypatch, capsys):
    monkeypatch.setattr(chatgpt_models, "chatgpt_signed_in", lambda: True)
    monkeypatch.setattr(
        chatgpt_models,
        "list_models",
        lambda: [
            {"id": "model-a", "name": "Model A", "visibility": "list"},
            {"id": "model-b", "name": "Model B", "visibility": "hide"},
        ],
    )
    assert chatgpt_models.main() == 0
    out = capsys.readouterr().out
    assert "model-a" in out
    assert "model-b" in out
    assert "(hidden in the app)" in out
