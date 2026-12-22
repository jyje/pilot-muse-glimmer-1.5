import logging

import httpx2
import openai
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START

from case01_hello.graph import build_graph
from pilot_kit.retry import DEFAULT_ATTEMPTS


async def test_the_graph_answers_with_the_injected_model():
    llm = GenericFakeChatModel(messages=iter([AIMessage("Hello!")]))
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
    assert replies == ["Hello!"]


async def test_a_transient_model_error_is_retried(monkeypatch):
    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr("pilot_kit.retry.asyncio.sleep", no_sleep)

    class FlakyLLM:
        calls = 0

        async def ainvoke(self, *_args, **_kwargs):
            FlakyLLM.calls += 1
            if FlakyLLM.calls == 1:
                raise ConnectionResetError("reset by peer")
            return AIMessage("recovered")

    result = await build_graph(llm=FlakyLLM()).ainvoke({"messages": [HumanMessage("hi")]})  # ty: ignore[invalid-argument-type]
    assert result["messages"][-1].content == "recovered"
    assert FlakyLLM.calls == 2


class CountingLLM:
    """A chat model that fails with the queued errors, then answers. Counts underlying calls."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    async def ainvoke(self, *_args, **_kwargs):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return AIMessage("recovered")


async def run_graph(llm: CountingLLM):
    graph = build_graph(llm=llm)  # ty: ignore[invalid-argument-type]
    return await graph.ainvoke({"messages": [HumanMessage("hi")]})


async def test_a_transient_error_costs_exactly_the_default_number_of_model_calls(monkeypatch):
    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr("pilot_kit.retry.asyncio.sleep", no_sleep)
    llm = CountingLLM(*[TimeoutError("slow")] * 10)
    with pytest.raises(TimeoutError):
        await run_graph(llm)
    assert llm.calls == DEFAULT_ATTEMPTS


async def test_a_permanent_error_costs_exactly_one_model_call():
    request = httpx2.Request("POST", "https://example.invalid")
    error = openai.AuthenticationError(
        "bad key", response=httpx2.Response(401, request=request), body=None
    )
    llm = CountingLLM(error)
    with pytest.raises(openai.AuthenticationError):
        await run_graph(llm)
    assert llm.calls == 1


async def test_cli_main_prints_provider_and_reply(monkeypatch, capsys):
    from case01_hello import main as cli_main

    class FakeGraph:
        async def ainvoke(self, state):
            assert state["messages"][0].content == "ping"
            return {"messages": [AIMessage("pong")]}

    monkeypatch.setattr(cli_main, "load_env", lambda: None)
    monkeypatch.setattr(cli_main, "provider_name", lambda: "nim")
    monkeypatch.setattr(cli_main, "model_name", lambda: "test-model")
    monkeypatch.setattr(cli_main, "graph", FakeGraph())

    await cli_main.main("ping")
    out = capsys.readouterr().out
    assert "LLM: nim / test-model" in out
    assert "> ping" in out
    assert "pong" in out
