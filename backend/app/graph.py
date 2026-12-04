"""LangGraph reasoning loop.

Nodes: retrieve -> tools -> decide -> (answer | escalate)
- retrieve: RAG over policy chunks, tier-filtered once identity is known.
- tools: chains get_identity -> get_subscription_tier -> get_contract_status
  -> get_tier_docs; failures are caught per-tool and recorded, never fatal.
- decide: confidence = best chunk score (normalised). Below
  CONFIDENCE_THRESHOLD the agent escalates to a human instead of answering.
- answer: real LLM when OPENAI_API_KEY is set (guardrailed prompt, mock
  fallback on any failure), else the deterministic mock composer (Day 1).
  It quotes ONLY retrieved chunks + tool facts. Keep the same
  inputs/outputs so the guardrails still apply.
"""
from __future__ import annotations

import os
import time
from typing import TypedDict

from langgraph.graph import END, StateGraph

from .observability import TRACE_LOG, Trace
from .retrieval import get_store
from . import llm as llm_mod
from . import tools as mock_tools

CONFIDENCE_THRESHOLD = 0.35
STORE = get_store(os.environ.get("DATABASE_URL") or None)


class AgentState(TypedDict, total=False):
    session_id: str
    message: str
    email: str | None
    simulate_failure: list[str]
    chunks: list
    tool_results: list
    customer: dict | None
    tier: str | None
    confidence: float
    escalated: bool
    answer: str
    trace: Trace


def _confidence(chunks) -> float:
    if not chunks:
        return 0.0
    # lexical scores are small; normalise so a solid 2-term overlap clears 0.35
    return round(min(1.0, max(c.score for c in chunks) * 2.5), 3)


def retrieve(state: AgentState) -> AgentState:
    chunks = STORE.search(state["message"], tier=state.get("tier"), top_k=4)
    state["chunks"] = chunks
    state["confidence"] = _confidence(chunks)
    state["trace"].chunks_used = [c.chunk_id for c in chunks]
    return state


def run_tools(state: AgentState) -> AgentState:
    results, customer, tier = [], None, None
    fail = set(state.get("simulate_failure") or [])
    email = state.get("email")
    if email:
        try:
            r = mock_tools.get_identity(email, fail="get_identity" in fail)
            results.append(r)
            customer = r["result"] if isinstance(r["result"], dict) and "customer_id" in r["result"] else None
        except mock_tools.ToolError as e:
            results.append({"tool": "get_identity", "error": str(e)})
        if customer:
            for fn_name, fn in (
                ("get_subscription_tier",
                 lambda: mock_tools.get_subscription_tier(customer["customer_id"], fail="get_subscription_tier" in fail)),
                ("get_contract_status",
                 lambda: mock_tools.get_contract_status(customer["customer_id"], fail="get_contract_status" in fail)),
            ):
                try:
                    results.append(fn())
                except mock_tools.ToolError as e:
                    results.append({"tool": fn_name, "error": str(e)})
            tier = customer.get("subscription_tier")
            try:
                results.append(mock_tools.get_tier_docs(tier, fail="get_tier_docs" in fail))
            except mock_tools.ToolError as e:
                results.append({"tool": "get_tier_docs", "error": str(e)})
            try:
                results.append(mock_tools.simulate_action(
                    "apply_tier_entitlements", customer["customer_id"],
                    fail="simulate_action" in fail))
            except mock_tools.ToolError as e:
                results.append({"tool": "simulate_action", "error": str(e)})
    state["tool_results"] = results
    state["customer"] = customer
    state["tier"] = tier
    state["trace"].tools_called = [r.get("tool") for r in results]
    return state


def decide(state: AgentState) -> str:
    return "escalate" if state["confidence"] < CONFIDENCE_THRESHOLD else "answer"


def generate_answer(state: AgentState) -> str:
    """Answer from retrieved chunks + tool facts.

    Day 2-3: tries the real LLM first (OPENAI_API_KEY set). The prompt
    contains ONLY retrieved chunks + tool facts, and the system prompt
    forbids inventing policy. Any LLM failure falls back to the mock
    composer — a model outage never breaks chat, and low confidence
    still routes to escalate() before this runs.
    """
    client = llm_mod.get_client()
    if client is not None:
        try:
            system, user = llm_mod.build_answer_prompt(
                state["chunks"], state.get("tool_results") or [],
                state.get("customer"), state["message"])
            text, usage = client.complete(system, user)
            state["trace"].model = client.chat_model
            if usage:
                state["trace"].tokens_in_est = usage.get("prompt_tokens") or state["trace"].tokens_in_est
                state["trace"].tokens_out_est = usage.get("completion_tokens") or state["trace"].tokens_out_est
            return text
        except Exception as e:  # fall through to the mock composer
            state["trace"].error = f"LLM fallback: {e}"
    return generate_mock_answer(state)


def generate_mock_answer(state: AgentState) -> str:
    """Deterministic composer — answers ONLY from retrieved chunks + tool facts.

    Every policy statement carries an inline citation marker [n], and the
    answer ends with a Sources block mapping each marker to the exact
    policy document and chunk it came from (with the retrieval score).
    """
    lines = []
    if state.get("customer"):
        c = state["customer"]
        lines.append(f"Thanks — I found your account ({c['name']}, {c['plan']}, "
                     f"contract {c['contract_status']}).")
    used = state["chunks"][:3]
    for i, chunk in enumerate(used, start=1):
        lines.append(f"[{i}] From our {chunk.title} policy: {chunk.text}")
    if used:
        sources = "\n".join(
            f"[{i}] {c.title} — doc {c.doc_id}, chunk {c.chunk_id}, "
            f"retrieval score {c.score}"
            for i, c in enumerate(used, start=1))
        lines.append(f"Sources:\n{sources}")
        lines.append("If that doesn't cover it, I can escalate you to a human agent — just say so.")
    return "\n\n".join(lines)


def answer(state: AgentState) -> AgentState:
    state["answer"] = generate_answer(state)
    state["escalated"] = False
    return state


def escalate(state: AgentState) -> AgentState:
    state["answer"] = (
        "I don't have a confident answer from our support policies for that, "
        "so I'm escalating you to a human agent rather than guessing. "
        "A human will pick this up — your question and the policies I checked "
        "are attached to the handover.")
    state["escalated"] = True
    return state


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("retrieve", retrieve)
    graph.add_node("tools", run_tools)
    graph.add_node("answer", answer)
    graph.add_node("escalate", escalate)
    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "tools")
    graph.add_conditional_edges("tools", decide, {"answer": "answer", "escalate": "escalate"})
    graph.add_edge("answer", END)
    graph.add_edge("escalate", END)
    return graph.compile()


GRAPH = build_graph()


def run_turn(session_id: str, message: str, email: str | None = None,
             simulate_failure: list[str] | None = None) -> dict:
    trace = Trace(trace_id=f"tr-{int(time.time()*1000)}", session_id=session_id,
                  started_at=time.monotonic(),
                  tokens_in_est=max(1, len(message) // 4))
    state: AgentState = {"session_id": session_id, "message": message, "email": email,
                         "simulate_failure": simulate_failure or [], "trace": trace}
    try:
        result = GRAPH.invoke(state)
    except Exception as e:  # fallback: never crash the chat on a graph error
        trace.error = str(e)
        trace.finish()
        TRACE_LOG.add(trace)
        return {"answer": "Something went wrong on my side — I've flagged this for a "
                          "human agent.", "escalated": True, "confidence": 0.0,
                "chunks": [], "citations": [], "tools": [], "trace": trace}
    trace.confidence = result.get("confidence", 0.0)
    trace.escalated = result.get("escalated", False)
    trace.tokens_out_est = max(1, len(result.get("answer", "")) // 4)
    trace.finish()
    TRACE_LOG.add(trace)
    return {"answer": result.get("answer", ""), "escalated": result.get("escalated", False),
            "confidence": result.get("confidence", 0.0),
            "chunks": [{"chunk_id": c.chunk_id, "title": c.title, "score": c.score}
                       for c in result.get("chunks", [])],
            "citations": [{"n": i + 1, "chunk_id": c.chunk_id, "doc_id": c.doc_id,
                           "title": c.title, "tier": c.tier, "score": c.score,
                           "excerpt": c.text[:180]}
                          for i, c in enumerate(result.get("chunks", [])[:3])],
            "tools": result.get("tool_results", []), "trace": trace}
