"""The doctor's live check goes through the same retry owner as the graphs."""

import pytest
from langchain_core.messages import AIMessage

import doctor
from pilot_kit.retry import DEFAULT_ATTEMPTS


class CountingModel:
    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    async def ainvoke(self, *_args, **_kwargs):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return AIMessage("ok")


@pytest.fixture
def setup(monkeypatch):
    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr("pilot_kit.retry.asyncio.sleep", no_sleep)
    monkeypatch.setattr(doctor, "chatgpt_signed_in", lambda: True)

    def use(model: CountingModel) -> CountingModel:
        monkeypatch.setattr(doctor, "make_chat_model", lambda: model)
        return model

    return use


def test_a_transient_failure_is_retried_and_the_check_passes(setup):
    model = setup(CountingModel(ConnectionResetError("reset"), TimeoutError("slow")))
    assert doctor.llm_section("openai") is True
    assert model.calls == DEFAULT_ATTEMPTS


def test_a_permanent_failure_is_reported_after_one_call(setup):
    model = setup(CountingModel(ValueError("rejected")))
    assert doctor.llm_section("openai") is False
    assert model.calls == 1


def test_a_backend_that_stays_down_is_reported_after_the_default_number_of_calls(setup):
    model = setup(CountingModel(*[TimeoutError("slow")] * 10))
    assert doctor.llm_section("openai") is False
    assert model.calls == DEFAULT_ATTEMPTS


def test_env_section_checks_openai_and_nim_and_invalid_provider(monkeypatch, capsys):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)
    monkeypatch.setattr(doctor, "chatgpt_signed_in", lambda: True)
    assert doctor.env_section("openai") is True
    assert "[PASS]" in capsys.readouterr().out

    monkeypatch.setattr(doctor, "chatgpt_signed_in", lambda: False)
    assert doctor.env_section("openai") is False
    assert "chatgpt_login" in capsys.readouterr().out

    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    assert doctor.env_section("nim") is True
    assert "hosted: key set" in capsys.readouterr().out

    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_BASE_URL", "http://127.0.0.1:8000/v1")
    assert doctor.env_section("nim") is True
    assert "self-hosted" in capsys.readouterr().out

    monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)
    assert doctor.env_section("nim") is False
    assert "[FAIL]" in capsys.readouterr().out

    assert doctor.env_section("unknown") is False
    assert "n/a" in capsys.readouterr().out


def test_product_section_skips_when_vllm_not_configured(monkeypatch, capsys):
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.setattr(doctor, "find_dcode_binary", lambda: None)
    assert doctor.product_section() is True
    assert "[SKIP]" in capsys.readouterr().out


def test_env_section_accepts_vllm_provider(monkeypatch, capsys):
    monkeypatch.setenv("LLM_PROVIDER", "vllm")
    monkeypatch.setenv("VLLM_BASE_URL", "http://127.0.0.1:8000/v1")
    assert doctor.env_section("vllm") is True
    out = capsys.readouterr().out
    assert "[PASS] VLLM_BASE_URL configured" in out
    assert "meta-models/Muse-Glimmer-1.5-30B" in out


def test_llm_section_skips_unconfigured_providers(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "chatgpt_signed_in", lambda: False)
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)

    assert doctor.llm_section("unknown") is True
    assert "invalid LLM_PROVIDER" in capsys.readouterr().out

    assert doctor.llm_section("vllm") is True
    assert "VLLM_BASE_URL is not set" in capsys.readouterr().out

    assert doctor.llm_section("openai") is True
    assert "not signed in" in capsys.readouterr().out

    assert doctor.llm_section("nim") is True
    assert "no NVIDIA_API_KEY" in capsys.readouterr().out


def test_main_returns_exit_code_from_sections(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "provider_name", lambda: "openai")
    monkeypatch.setattr(doctor, "env_section", lambda _provider: True)
    monkeypatch.setattr(doctor, "product_section", lambda: True)
    monkeypatch.setattr(doctor, "llm_section", lambda _provider: True)
    assert doctor.main() == 0
    assert "All checks passed" in capsys.readouterr().out

    monkeypatch.setattr(doctor, "llm_section", lambda _provider: False)
    assert doctor.main() == 1
    assert "Some checks failed" in capsys.readouterr().out
