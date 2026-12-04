"""Real-model seam (Day 2-3): OpenAI chat + embeddings over httpx.

No new dependency: httpx is already in requirements.txt. The client is
only constructed when OPENAI_API_KEY is set; without it the app keeps
using the deterministic mock composer and the lexical store, so the
scaffold still runs with zero config.

Guardrails live here, not in the caller:
- the LLM sees ONLY retrieved policy chunks + tool facts + the user message;
- the system prompt forbids inventing policy, amounts, deadlines or
  procedures not in those chunks, and tells it to say it doesn't know
  rather than guess;
- any API failure returns to the caller as an exception, and the caller
  falls back to the mock composer — a model outage never breaks chat.
"""
from __future__ import annotations

import os

import httpx

DEFAULT_CHAT_MODEL = "gpt-4o-mini"
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
OPENAI_BASE_URL = "https://api.openai.com/v1"

ANSWER_SYSTEM_PROMPT = (
    "You are Loopp's customer-support agent. Answer ONLY from the support "
    "policy excerpts and account facts provided below. Do not invent policy, "
    "amounts, deadlines, or procedures that are not in those excerpts. If "
    "the excerpts do not cover the question, say so plainly and offer to "
    "escalate to a human agent. Be concise and friendly. Cite your sources "
    "inline using the bracketed number of each excerpt you relied on, "
    "e.g. [1], and never cite a number that was not provided."
)


class OpenAIClient:
    """Thin OpenAI wrapper (chat completions + embeddings)."""

    def __init__(self, api_key: str, chat_model: str = DEFAULT_CHAT_MODEL,
                 embedding_model: str = DEFAULT_EMBEDDING_MODEL,
                 base_url: str = OPENAI_BASE_URL,
                 http_client: httpx.Client | None = None):
        self.api_key = api_key
        self.chat_model = chat_model
        self.embedding_model = embedding_model
        self.base_url = base_url.rstrip("/")
        self._http = http_client or httpx.Client(timeout=30.0)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"}

    def complete(self, system: str, user: str) -> tuple[str, dict]:
        """Return (answer_text, usage_dict). Raises on any API failure."""
        resp = self._http.post(
            f"{self.base_url}/chat/completions", headers=self._headers(),
            json={"model": self.chat_model,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": user}],
                  "temperature": 0.2})
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip(), data.get("usage") or {}

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding per input text. Raises on any API failure."""
        resp = self._http.post(
            f"{self.base_url}/embeddings", headers=self._headers(),
            json={"model": self.embedding_model, "input": texts})
        resp.raise_for_status()
        data = resp.json()
        return [item["embedding"] for item in sorted(data["data"], key=lambda d: d["index"])]


_CLIENT: OpenAIClient | None = None


def get_client() -> OpenAIClient | None:
    """Real client when OPENAI_API_KEY is set, else None (mock path)."""
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None
    _CLIENT = OpenAIClient(
        api_key,
        chat_model=os.environ.get("LLM_MODEL", DEFAULT_CHAT_MODEL),
        embedding_model=os.environ.get("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL))
    return _CLIENT


def build_answer_prompt(chunks, tool_results, customer, message: str) -> tuple[str, str]:
    """Assemble the (system, user) prompt from retrieved context only."""
    context_lines = []
    if customer:
        context_lines.append(
            f"Account: {customer['name']}, plan {customer['plan']}, "
            f"contract {customer['contract_status']}.")
    for i, chunk in enumerate(chunks[:3]):
        context_lines.append(f"[{i + 1}] {chunk.title} ({chunk.chunk_id}): {chunk.text}")
    for result in tool_results or []:
        if isinstance(result.get("result"), dict):
            context_lines.append(f"Tool {result['tool']}: {result['result']}")
    user = ("Policy excerpts and account facts:\n" + "\n\n".join(context_lines)
            + f"\n\nCustomer question: {message}")
    return ANSWER_SYSTEM_PROMPT, user
