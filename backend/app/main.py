"""FastAPI app: health, SSE chat, session memory, traces, policies."""
from __future__ import annotations

import json
import time
from collections import defaultdict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .graph import run_turn
from .observability import TRACE_LOG
from .policies import POLICIES

app = FastAPI(title="Loopp Support AI Agent")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

# Session memory: in-memory for the scaffold; chat + voice share session_id.
SESSIONS: dict[str, list[dict]] = defaultdict(list)


class ChatRequest(BaseModel):
    session_id: str
    message: str
    email: str | None = None  # mock identity lookup, e.g. demo@example.com
    simulate_failure: list[str] = Field(default_factory=list)  # e.g. ["get_identity"]


@app.get("/health")
def health():
    return {"ok": True, "service": "loopp-support-agent", "version": "1.0"}


@app.get("/api/policies")
def policies():
    return [{"doc_id": p.doc_id, "title": p.title, "tier": p.tier} for p in POLICIES]


@app.post("/api/chat")
def chat(req: ChatRequest):
    """SSE stream: token-ish chunks, then a final event with trace metadata."""
    result = run_turn(req.session_id, req.message, email=req.email,
                      simulate_failure=req.simulate_failure)
    SESSIONS[req.session_id].append({"role": "user", "message": req.message})
    SESSIONS[req.session_id].append({"role": "assistant", "message": result["answer"]})

    def stream():
        answer = result["answer"]
        # Stream in word chunks so the UI can render progressively.
        for word in answer.split(" "):
            yield f"data: {json.dumps({'type': 'token', 'text': word + ' '})}\n\n"
        yield f"data: {json.dumps({'type': 'done', 'escalated': result['escalated'], 'confidence': result['confidence'], 'chunks': result['chunks'], 'citations': result['citations'], 'tools': result['tools'], 'latency_ms': result['trace'].latency_ms, 'cost_usd_est': result['trace'].cost_usd_est})}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    return {"session_id": session_id, "messages": SESSIONS.get(session_id, [])}


@app.get("/api/traces")
def traces():
    return [{"trace_id": t.trace_id, "session_id": t.session_id,
             "latency_ms": t.latency_ms, "tokens_in_est": t.tokens_in_est,
             "tokens_out_est": t.tokens_out_est, "cost_usd_est": t.cost_usd_est,
             "tools_called": t.tools_called, "chunks_used": t.chunks_used,
             "confidence": t.confidence, "escalated": t.escalated,
             "model": t.model,
             "error": t.error} for t in TRACE_LOG.all()]
