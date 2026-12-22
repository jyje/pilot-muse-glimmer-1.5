"""Offline tests for Case 01: FakeLLM DAG verification, profile CLI, and smoke runner."""

import logging

import httpx2
import openai
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START

from case01_vllm_serving import main as serving_main
from case01_vllm_serving.graph import build_graph
from pilot_kit.retry import DEFAULT_ATTEMPTS
from pilot_kit.vllm_gateway import VLLMResponse


async def test_the_graph_answers_with_the_injected_model():
    llm = GenericFakeChatModel(messages=iter([AIMessage("Hello from Muse Glimmer 1.5!")]))
    graph = build_graph(llm=llm)
    edges = [(edge.source, edge.target) for edge in graph.get_graph().edges]
    logger = logging.getLogger(__name__)
    logger.info("DAG edges: %s", edges)
    assert set(edges) == {(START, "respond"), ("respond", END)}

    nodes = []
    replies = []
    async for update in graph.astream({"messages": [HumanMessage("hi")]}, stream_mode="updates"):
        nodes.extend(update)
        for node, payload in update.items():
            replies.extend(message.content for message in payload["messages"])
            logger.info("Executed node=%s; FakeLLM replies=%s", node, replies)

    assert nodes == ["respond"]
    assert replies == ["Hello from Muse Glimmer 1.5!"]


class CountingLLM:
    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    async def ainvoke(self, *_args, **_kwargs):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return AIMessage("recovered")


async def test_transient_and_permanent_errors_follow_retry_contract(monkeypatch):
    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr("pilot_kit.retry.asyncio.sleep", no_sleep)

    flaky = CountingLLM(*[TimeoutError("slow")] * 10)
    with pytest.raises(TimeoutError):
        await build_graph(llm=flaky).ainvoke({"messages": [HumanMessage("hi")]})  # ty: ignore[invalid-argument-type]
    assert flaky.calls == DEFAULT_ATTEMPTS

    request = httpx2.Request("POST", "https://example.invalid")
    permanent = CountingLLM(
        openai.AuthenticationError(
            "bad key", response=httpx2.Response(401, request=request), body=None
        )
    )
    with pytest.raises(openai.AuthenticationError):
        await build_graph(llm=permanent).ainvoke({"messages": [HumanMessage("hi")]})  # ty: ignore[invalid-argument-type]
    assert permanent.calls == 1


def test_cli_lists_profiles_and_prints_ada_2x_command(capsys):
    assert serving_main.main(["--list-profiles"]) == 0
    listed = capsys.readouterr().out
    assert "ada-2x-tp2" in listed
    assert "colab-g4-nvfp4" in listed

    assert serving_main.main(["--profile", "ada-2x-tp2", "--mode", "docker", "--dflash"]) == 0
    rendered = capsys.readouterr().out
    assert "vllm/vllm-openai:muse-glimmer-15" in rendered
    assert "--tensor-parallel-size 2" in rendered
    assert "--disable-custom-all-reduce" in rendered


async def test_smoke_runner_uses_gateway_protocol(capsys):
    class FakeGateway:
        def health(self) -> bool:
            return True

        async def ahealth(self) -> bool:
            return True

        def list_models(self) -> list[str]:
            return ["meta-models/Muse-Glimmer-1.5-30B"]

        async def alist_models(self) -> list[str]:
            return ["meta-models/Muse-Glimmer-1.5-30B"]

        def ask(self, prompt: str, **_kwargs) -> VLLMResponse:
            return VLLMResponse(model="meta-models/Muse-Glimmer-1.5-30B", content="ok")

        async def aask(self, prompt: str, **_kwargs) -> VLLMResponse:
            return VLLMResponse(
                model="meta-models/Muse-Glimmer-1.5-30B",
                content="def binary_search(): ...",
                reasoning_content="Use two pointers.",
                finish_reason="stop",
            )

    rc = await serving_main.run_smoke(FakeGateway(), prompt="Write binary search")
    assert rc == 0
    out = capsys.readouterr().out
    assert "[PASS] /health ok" in out
    assert "[Reasoning] Use two pointers." in out
    assert "[Content] def binary_search(): ..." in out
