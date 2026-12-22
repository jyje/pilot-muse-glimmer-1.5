"""Offline unit tests for the vLLM OpenAI-compatible gateway."""

from types import SimpleNamespace

import httpx
import pytest

from pilot_kit import vllm_gateway
from pilot_kit.vllm_gateway import HttpVLLMGateway, health_url_from_base


@pytest.mark.parametrize(
    ("base", "expected"),
    [
        ("http://127.0.0.1:8000/v1", "http://127.0.0.1:8000/health"),
        ("http://127.0.0.1:8000/v1/", "http://127.0.0.1:8000/health"),
        ("http://localhost:9000", "http://localhost:9000/health"),
    ],
)
def test_health_url_derivation(base, expected):
    assert health_url_from_base(base) == expected


def test_parse_completion_extracts_reasoning_and_tool_calls():
    tool_call = SimpleNamespace(
        id="call_1",
        function=SimpleNamespace(name="read_gpu_status", arguments='{"gpu_index": 0}'),
    )
    completion = SimpleNamespace(
        model="meta-models/Muse-Glimmer-1.5-30B",
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(
                    content="",
                    reasoning_content="Check GPU 0 first.",
                    tool_calls=[tool_call],
                ),
            )
        ],
    )
    parsed = vllm_gateway._parse_completion(completion)
    assert parsed.model == "meta-models/Muse-Glimmer-1.5-30B"
    assert parsed.reasoning_content == "Check GPU 0 first."
    assert parsed.tool_calls == [
        {"id": "call_1", "name": "read_gpu_status", "arguments": '{"gpu_index": 0}'}
    ]
    assert parsed.finish_reason == "tool_calls"


def test_parse_completion_reads_reasoning_from_model_extra():
    completion = SimpleNamespace(
        model="meta-models/Muse-Glimmer-1.5-30B",
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(
                    content="Done",
                    model_extra={"reasoning": "step by step"},
                    tool_calls=[],
                ),
            )
        ],
    )
    parsed = vllm_gateway._parse_completion(completion)
    assert parsed.reasoning_content == "step by step"
    assert parsed.content == "Done"


def test_http_gateway_health_and_empty_prompt_validation(monkeypatch):
    gateway = HttpVLLMGateway(base_url="http://127.0.0.1:8000/v1", api_key="not-needed")

    monkeypatch.setattr(httpx, "get", lambda _url, timeout: SimpleNamespace(status_code=200))
    assert gateway.health() is True

    def raise_connect(_url, timeout):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", raise_connect)
    assert gateway.health() is False

    with pytest.raises(ValueError, match="Prompt must not be empty"):
        gateway.ask("   ")
