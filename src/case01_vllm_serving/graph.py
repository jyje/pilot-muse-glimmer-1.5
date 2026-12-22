"""Minimal LangGraph wrapper around the configured chat model (vLLM by default).

The graph builds lazily so importing this module requires no running server or credentials.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from pilot_kit.llm import make_chat_model
from pilot_kit.retry import with_retries


class ServingState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def build_graph(*, llm: BaseChatModel | None = None):
    """Build a single-node verification graph; tests inject a FakeLLM."""
    model = llm
    model_lock = asyncio.Lock()

    async def chat_model() -> BaseChatModel:
        nonlocal model
        async with model_lock:
            if model is None:
                model = await asyncio.to_thread(make_chat_model)
            return model

    async def respond(state: ServingState) -> dict:
        chat = await chat_model()
        reply = await with_retries(lambda: chat.ainvoke(state["messages"]))
        return {"messages": [reply]}

    # ty does not yet accept a TypedDict class where langgraph wants its state type var.
    builder = StateGraph(ServingState)  # ty: ignore[invalid-argument-type]
    builder.add_node("respond", respond)
    builder.add_edge(START, "respond")
    builder.add_edge("respond", END)
    return builder.compile()


graph = build_graph()
