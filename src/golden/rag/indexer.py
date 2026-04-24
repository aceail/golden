from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Document:
    id: str
    text: str
    meta: dict = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Retrieval:
    doc_id: str
    score: float
    snippet: str


class GoldenIndexer:
    """Qdrant + LlamaIndex wrapper. Implementation deferred to Sprint 1.

    References:
    - plan.md (Phase 1 RAG via LLM Augmenter)
    - .omc/plans/initial_plan_v3.md Sprint 1 Data Flywheel
    """

    def __init__(self, qdrant_url: str, collection: str = "golden-rag") -> None:
        self.qdrant_url = qdrant_url
        self.collection = collection

    def ingest(self, docs: Iterable[Document]) -> int:
        raise NotImplementedError("Sprint 1: ingest via LlamaIndex + Qdrant")

    def query(self, text: str, k: int = 5) -> list[Retrieval]:
        raise NotImplementedError("Sprint 1: vector search via Qdrant")
