"""Retrieval: chunking + a store interface with three backends.

- InMemoryStore (default, no key): lexical retrieval. Dev fallback.
- EmbeddingStore (OPENAI_API_KEY set, no DATABASE_URL): real embeddings
  from the LLM client, cosine similarity, in-memory. Lazy: chunks are
  embedded on the first search, then cached.
- PgVectorStore (DATABASE_URL set): real vector search in Postgres +
  pgvector. `embed()` delegates to the OpenAI client; ingest via
  retrieval.ingest_pgvector().

Chunking: ~400-600 tokens, ~80 tokens overlap. 1 token ~= 4 chars, so
chunks are ~1600-2400 chars with ~320 chars overlap, split on sentence
boundaries where possible.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field

from .policies import POLICIES, PolicyDoc

CHUNK_CHARS = 2000
OVERLAP_CHARS = 320


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    tier: str
    text: str
    score: float = 0.0


def chunk_text(text: str, chunk_chars: int = CHUNK_CHARS,
               overlap_chars: int = OVERLAP_CHARS) -> list[str]:
    """Split on sentence boundaries into ~chunk_chars windows with overlap."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks, current = [], ""
    for sentence in sentences:
        if len(current) + len(sentence) + 1 > chunk_chars and current:
            chunks.append(current.strip())
            # overlap: keep the tail of the previous chunk
            current = current[-overlap_chars:] + " " + sentence
        else:
            current = (current + " " + sentence).strip()
    if current.strip():
        chunks.append(current.strip())
    return chunks or [text]


def build_chunks(docs: list[PolicyDoc] | None = None) -> list[Chunk]:
    out: list[Chunk] = []
    for doc in docs or POLICIES:
        for i, part in enumerate(chunk_text(doc.text)):
            out.append(Chunk(chunk_id=f"{doc.doc_id}#c{i}", doc_id=doc.doc_id,
                             title=doc.title, tier=doc.tier, text=part))
    return out


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


class InMemoryStore:
    """Lexical retrieval (token-overlap, length-normalised). Dev fallback."""

    def __init__(self, chunks: list[Chunk] | None = None):
        self.chunks = chunks or build_chunks()

    def search(self, query: str, tier: str | None = None, top_k: int = 4) -> list[Chunk]:
        q = _tokens(query)
        scored: list[Chunk] = []
        for chunk in self.chunks:
            if tier and chunk.tier not in ("all", tier):
                continue
            overlap = len(q & _tokens(chunk.text))
            if overlap == 0:
                continue
            score = overlap / math.sqrt(len(_tokens(chunk.text)) or 1)
            scored.append(Chunk(**{**chunk.__dict__, "score": round(score, 4)}))
        scored.sort(key=lambda c: c.score, reverse=True)
        return scored[:top_k]


class EmbeddingStore(InMemoryStore):
    """Vector retrieval with real embeddings, in-memory.

    embed_fn(texts) -> vectors; defaults to the OpenAI client when
    OPENAI_API_KEY is set. Embeddings are computed lazily on the first
    search and cached, so importing the app costs no API calls.
    """

    def __init__(self, chunks: list[Chunk] | None = None, embed_fn=None):
        super().__init__(chunks)
        self._embed_fn = embed_fn
        self._vectors: list[list[float]] | None = None

    def _ensure_vectors(self) -> list[list[float]]:
        if self._vectors is None:
            embed_fn = self._embed_fn
            if embed_fn is None:
                from .llm import get_client
                client = get_client()
                if client is None:
                    raise RuntimeError(
                        "EmbeddingStore needs OPENAI_API_KEY (or an embed_fn).")
                embed_fn = client.embed
            self._vectors = embed_fn([c.text for c in self.chunks])
        return self._vectors

    def search(self, query: str, tier: str | None = None, top_k: int = 4) -> list[Chunk]:
        vectors = self._ensure_vectors()
        query_vec = _default_embed_fn()([query])[0] if self._embed_fn is None \
            else self._embed_fn([query])[0]
        scored: list[Chunk] = []
        for chunk, vec in zip(self.chunks, vectors):
            if tier and chunk.tier not in ("all", tier):
                continue
            score = _cosine(query_vec, vec)
            scored.append(Chunk(**{**chunk.__dict__, "score": round(score, 4)}))
        scored.sort(key=lambda c: c.score, reverse=True)
        return scored[:top_k]


def _default_embed_fn():
    from .llm import get_client
    client = get_client()
    if client is None:
        raise RuntimeError("EmbeddingStore needs OPENAI_API_KEY (or an embed_fn).")
    return client.embed


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


class PgVectorStore:
    """pgvector backend — requires DATABASE_URL + OPENAI_API_KEY.

    Run once to create the table and ingest policy chunks:
        python -m app.retrieval  (or call ingest_pgvector(store))
    Requires psycopg[binary] and pgvector (see requirements.txt).
    """

    def __init__(self, database_url: str, embed_fn=None):
        self.database_url = database_url
        self._embed_fn = embed_fn

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._embed_fn is not None:
            return self._embed_fn(texts)
        from .llm import get_client
        client = get_client()
        if client is None:
            raise RuntimeError(
                "PgVectorStore.embed() needs OPENAI_API_KEY (or an embed_fn).")
        return client.embed(texts)

    def _connect(self):
        try:
            import psycopg
        except ImportError as e:  # pragma: no cover - needs a live DB install
            raise RuntimeError(
                "PgVectorStore needs psycopg[binary] installed "
                "(see requirements.txt).") from e
        return psycopg.connect(self.database_url)

    def ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS policy_chunks ("
                " chunk_id TEXT PRIMARY KEY, doc_id TEXT, title TEXT,"
                " tier TEXT, text TEXT, embedding vector(1536))")
            conn.commit()

    def ingest(self, chunks: list[Chunk] | None = None) -> int:
        chunks = chunks or build_chunks()
        vectors = self.embed([c.text for c in chunks])
        self.ensure_schema()
        with self._connect() as conn:
            for chunk, vec in zip(chunks, vectors):
                conn.execute(
                    "INSERT INTO policy_chunks "
                    "(chunk_id, doc_id, title, tier, text, embedding) "
                    "VALUES (%s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (chunk_id) DO UPDATE SET embedding = EXCLUDED.embedding",
                    (chunk.chunk_id, chunk.doc_id, chunk.title, chunk.tier,
                     chunk.text, vec))
            conn.commit()
        return len(chunks)

    def search(self, query: str, tier: str | None = None, top_k: int = 4) -> list[Chunk]:
        query_vec = self.embed([query])[0]
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT chunk_id, doc_id, title, tier, text,"
                " 1 - (embedding <=> %s::vector) AS score"
                " FROM policy_chunks"
                " WHERE (%s IS NULL OR tier IN ('all', %s))"
                " ORDER BY embedding <=> %s::vector LIMIT %s",
                (query_vec, tier, tier, query_vec, top_k)).fetchall()
        return [Chunk(chunk_id=r[0], doc_id=r[1], title=r[2], tier=r[3],
                      text=r[4], score=round(float(r[5]), 4)) for r in rows]


def ingest_pgvector(database_url: str | None = None) -> int:
    """Create the pgvector table and ingest all policy chunks."""
    store = PgVectorStore(database_url or os.environ["DATABASE_URL"])
    return store.ingest()


def get_store(database_url: str | None = None):
    if database_url:
        return PgVectorStore(database_url)
    if os.environ.get("OPENAI_API_KEY"):
        return EmbeddingStore()
    return InMemoryStore()


if __name__ == "__main__":  # python -m app.retrieval — ingest into pgvector
    print(f"Ingested {ingest_pgvector()} policy chunks into pgvector.")
