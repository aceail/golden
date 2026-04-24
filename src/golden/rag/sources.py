"""RAG source registry.

Sprint 0: empty stub.
Sprint 1: populate with tuples of (source_id, license, pii_class, storage_uri).
Korean PII gate (Presidio + PORORO/KLUE-NER) applies BEFORE any indexing.

See ralplan v3 Sprint 1 blocker B3.
"""

from __future__ import annotations

SOURCE_REGISTRY: dict[str, str] = {}
