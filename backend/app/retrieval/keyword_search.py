"""SQLite FTS5 BM25 keyword and exact-identifier retrieval."""

import json
import re
from typing import List, Optional, Sequence

from app.models.schemas import EvidenceItem
from app.services.storage_service import StorageService

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "does",
    "for", "from", "how", "in", "is", "it", "much", "of", "on", "or",
    "that", "the", "this", "to", "was", "were", "what", "which", "who",
    "with", "inside", "despite",
}


def _build_fts_query(raw_query: str) -> str:
    """Convert user question into a safe FTS5 OR query preserving exact IDs."""
    tokens = re.findall(r"[A-Za-z0-9_.:/@-]+", raw_query)
    cleaned: List[str] = []
    for tok in tokens:
        tok_stripped = tok.strip(".,:;!?\"'()[]{}")
        if not tok_stripped:
            continue
        if tok_stripped.lower() in _STOPWORDS and len(tok_stripped) < 5:
            continue
        safe = tok_stripped.replace('"', "")
        if safe:
            cleaned.append(f'"{safe}"')

    if not cleaned:
        return ""
    # Deduplicate preserving order
    seen = set()
    unique = []
    for item in cleaned:
        if item.lower() not in seen:
            seen.add(item.lower())
            unique.append(item)
    return " OR ".join(unique[:24])