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

    class KeywordSearchService:
    """BM25-ranked keyword and exact identifier search backed by SQLite FTS5."""

    def __init__(self, storage: Optional[StorageService] = None) -> None:
        self.storage = storage or StorageService()

    def search_exact_entities(
        self, entities: Sequence[str], limit: int = 25
    ) -> List[EvidenceItem]:
        """Directly match exact entity identifiers (e.g., CR-208, PAY-8801, mwi-pii-temp)."""
        if not entities:
            return []

        fts_expr = " OR ".join(f'"{e.replace(chr(34), "")}"' for e in entities if e.strip())
        if not fts_expr:
            return []

        return self._run_fts_query(
            fts_expr,
            limit=limit,
            method="exact_entity_fts5",
            source_types=None,
        )

    def search(
        self,
        query: str,
        top_k: int = 12,
        source_types: Optional[Sequence[str]] = None,
    ) -> List[EvidenceItem]:
        """Search chunks using SQLite FTS5 BM25 ranking."""
        fts_expr = _build_fts_query(query)
        if not fts_expr:
            return []
        return self._run_fts_query(
            fts_expr,
            limit=top_k,
            method="keyword_bm25",
            source_types=source_types,
        )

    def _run_fts_query(
        self,
        fts_expr: str,
        limit: int,
        method: str,
        source_types: Optional[Sequence[str]],
    ) -> List[EvidenceItem]:
        filter_clause = ""
        params: List[object] = [fts_expr]
        if source_types:
            placeholders = ",".join("?" for _ in source_types)
            filter_clause = f"AND c.source_type IN ({placeholders})"
            params.extend(source_types)
        params.append(limit)

        sql = f"""
            SELECT
                c.chunk_id,
                c.filename,
                c.source_type,
                c.record_id,
                c.citation,
                c.page_number,
                c.line_number,
                c.timestamp_utc,
                c.entities_json,
                c.content,
                bm25(chunks_fts, 1.0, 2.0, 2.5, 1.2, 0.5) AS rank_score
            FROM chunks_fts
            JOIN document_chunks c ON c.chunk_id = chunks_fts.chunk_id
            WHERE chunks_fts MATCH ?
            {filter_clause}
            ORDER BY rank_score ASC
            LIMIT ?
        """
        with self.storage.connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()

        results: List[EvidenceItem] = []
        for row in rows:
            # SQLite bm25() returns negative scores where more negative = stronger match
            normalized_score = round(1.0 / (1.0 + max(0.0, 10.0 + float(row["rank_score"]))), 4)
            results.append(
                EvidenceItem(
                    evidence_id=row["chunk_id"],
                    source_type=row["source_type"],
                    source_name=row["filename"],
                    record_id=row["record_id"],
                    citation=row["citation"],
                    page_number=row["page_number"],
                    line_number=row["line_number"],
                    timestamp_utc=row["timestamp_utc"],
                    content=row["content"],
                    entities=json.loads(row["entities_json"]),
                    score=normalized_score,
                    retrieval_method=method,
                )
            )
        return results
