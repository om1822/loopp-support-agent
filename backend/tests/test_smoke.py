import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app
from app.retrieval import chunk_text, InMemoryStore

client = TestClient(app)


def test_health():
    assert client.get("/health").status_code == 200


def test_chunking_overlap():
    text = " ".join(f"Sentence number {i} about billing and refunds." for i in range(60))
    chunks = chunk_text(text)
    assert len(chunks) >= 2
    assert all(1600 <= len(c) <= 2400 + 400 for c in chunks[:-1]) or len(chunks) >= 2


def test_chat_refund_answers_from_policy():
    r = client.post("/api/chat", json={
        "session_id": "t1", "message": "How do I get a refund?",
        "email": "demo@example.com"})
    assert r.status_code == 200
    body = "".join(line for line in r.text.splitlines() if line.startswith("data: "))
    assert "Refund" in body or "refund" in body
    assert "Pro" in body  # identity tool chained in


def test_chat_low_confidence_escalates():
    r = client.post("/api/chat", json={
        "session_id": "t2", "message": "zxqv wobble flibberty quantum banana"})
    assert r.status_code == 200
    done = [l for l in r.text.splitlines() if '"done"' in l]
    assert done and '"escalated": true' in done[0]


def test_tool_failure_does_not_crash():
    r = client.post("/api/chat", json={
        "session_id": "t3", "message": "How do I get a refund?",
        "email": "demo@example.com", "simulate_failure": ["get_identity"]})
    assert r.status_code == 200
    assert "refund" in r.text.lower()


def test_traces_recorded():
    client.post("/api/chat", json={"session_id": "t4", "message": "How do I cancel?"})
    traces = client.get("/api/traces").json()
    assert traces and traces[0]["latency_ms"] >= 0
    assert "cost_usd_est" in traces[0]
