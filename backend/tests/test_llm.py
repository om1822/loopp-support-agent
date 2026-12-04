import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import llm as llm_mod
from app.graph import generate_answer, AgentState
from app.observability import Trace
from app.retrieval import (Chunk, EmbeddingStore, PgVectorStore,
                           build_chunks, get_store)
import time


class FakeClient:
    chat_model = "fake-model"

    def __init__(self, answer="Canned LLM answer from the Refund policy.",
                 fail=False):
        self.answer = answer
        self.fail = fail

    def complete(self, system, user):
        assert "ONLY from the support policy" in system
        assert "Refund" in user or "refund" in user.lower()
        if self.fail:
            raise RuntimeError("model down")
        return self.answer, {"prompt_tokens": 120, "completion_tokens": 25}

    def embed(self, texts):
        # deterministic toy vectors: refund-ish text -> [1, 0], else [0, 1]
        return [[1.0, 0.0] if "refund" in t.lower() else [0.0, 1.0]
                for t in texts]


def _state(message="How do I get a refund?"):
    chunks = build_chunks()
    refund = [c for c in chunks if "refund" in c.text.lower()][:2]
    return {"session_id": "llm-t", "message": message, "chunks": refund,
            "tool_results": [], "customer": None,
            "trace": Trace(trace_id="tr-llm", session_id="llm-t",
                           started_at=time.monotonic())}


def test_llm_path_used_when_client_present(monkeypatch):
    monkeypatch.setattr(llm_mod, "get_client", lambda: FakeClient())
    state = _state()
    assert generate_answer(state) == "Canned LLM answer from the Refund policy."
    assert state["trace"].model == "fake-model"
    assert state["trace"].tokens_in_est == 120
    assert state["trace"].tokens_out_est == 25


def test_llm_failure_falls_back_to_mock(monkeypatch):
    monkeypatch.setattr(llm_mod, "get_client",
                        lambda: FakeClient(fail=True))
    state = _state()
    answer = generate_answer(state)
    assert "refund" in answer.lower()  # mock composer answered from chunks
    assert "LLM fallback" in (state["trace"].error or "")


def test_no_client_uses_mock(monkeypatch):
    monkeypatch.setattr(llm_mod, "get_client", lambda: None)
    state = _state()
    assert "refund" in generate_answer(state).lower()
    assert state["trace"].model is None


def test_embedding_store_ranks_by_cosine():
    fake = FakeClient()
    store = EmbeddingStore(embed_fn=fake.embed)
    results = store.search("How do I get a refund?")
    assert results and "refund" in results[0].text.lower()
    assert results[0].score > 0.9


def test_pgvector_embed_needs_key_or_fn(monkeypatch):
    monkeypatch.setattr(llm_mod, "get_client", lambda: None)
    monkeypatch.setattr(llm_mod, "_CLIENT", None)
    store = PgVectorStore("postgresql://localhost/loopp")
    try:
        store.embed(["hello"])
    except RuntimeError as e:
        assert "OPENAI_API_KEY" in str(e)
    else:
        raise AssertionError("expected RuntimeError")


def test_get_store_picks_embedding_store_with_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert isinstance(get_store(None), EmbeddingStore)
    monkeypatch.delenv("OPENAI_API_KEY")
    assert not isinstance(get_store(None), EmbeddingStore)
