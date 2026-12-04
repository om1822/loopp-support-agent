"""Observability: per-turn traces (latency, est. tokens, est. cost).

Kept in memory for the scaffold; the drawer reads GET /api/traces.
Token/cost figures are ESTIMATES (chars/4 when no real usage is reported).
Cost uses gpt-4o-mini's published rates (verified Dec 1, 2026:
$0.15 / 1M input tokens, $0.60 / 1M output tokens) — token counts are real
usage when the LLM path runs, chars/4 estimates otherwise.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

# gpt-4o-mini published rates (OpenAI, verified Dec 1, 2026):
# $0.15 / 1M input tokens, $0.60 / 1M output tokens.
COST_PER_1K_INPUT_TOKENS_USD = 0.00015
COST_PER_1K_OUTPUT_TOKENS_USD = 0.0006


@dataclass
class Trace:
    trace_id: str
    session_id: str
    started_at: float
    latency_ms: float = 0.0
    tokens_in_est: int = 0
    tokens_out_est: int = 0
    cost_usd_est: float = 0.0
    tools_called: list[str] = field(default_factory=list)
    chunks_used: list[str] = field(default_factory=list)
    confidence: float | None = None
    escalated: bool = False
    error: str | None = None
    model: str | None = None  # real model id when the LLM path ran, else None

    def finish(self):
        self.latency_ms = round((time.monotonic() - self.started_at) * 1000, 1)
        self.cost_usd_est = round(
            self.tokens_in_est / 1000 * COST_PER_1K_INPUT_TOKENS_USD
            + self.tokens_out_est / 1000 * COST_PER_1K_OUTPUT_TOKENS_USD,
            6,
        )


class TraceLog:
    def __init__(self, max_traces: int = 200):
        self._traces: list[Trace] = []
        self.max_traces = max_traces

    def add(self, trace: Trace):
        self._traces.append(trace)
        self._traces = self._traces[-self.max_traces:]

    def all(self) -> list[Trace]:
        return list(reversed(self._traces))


TRACE_LOG = TraceLog()
