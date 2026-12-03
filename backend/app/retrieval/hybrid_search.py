"""Hybrid retrieval combining FTS5 BM25, FAISS MMR semantic search, and exact ID match."""

from typing import Dict, List, Optional, Sequence

from app.ingestion.base import extract_entities
from app.models.schemas import EvidenceItem
from app.retrieval.keyword_search import KeywordSearchService
from app.retrieval.vector_search import VectorSearchService


class HybridSearchService:
    """Reciprocal Rank Fusion (RRF) over keyword, exact-entity, and semantic search."""

    def __init__(
        self,
        keyword_service: Optional[KeywordSearchService] = None,
        vector_service: Optional[VectorSearchService] = None,
    ) -> None:
        self.keyword_service = keyword_service or KeywordSearchService()
        self.vector_service = vector_service or VectorSearchService()

    def search(
        self,
        query: str,
        top_k: int = 12,
        extra_entities: Optional[Sequence[str]] = None,
        source_types: Optional[Sequence[str]] = None,
        use_vectors: bool = True,
    ) -> List[EvidenceItem]:
        """Fuse exact entity, BM25 keyword, and FAISS MMR semantic results using RRF."""
        entities = sorted(set(extract_entities(query)) | set(extra_entities or []))

        exact_hits = (
            self.keyword_service.search_exact_entities(entities, limit=top_k * 2)
            if entities
            else []
        )
        keyword_hits = self.keyword_service.search(
            query, top_k=top_k * 2, source_types=source_types
        )
        vector_hits = (
            self.vector_service.search(
                query, top_k=top_k * 2, fetch_k=max(35, top_k * 3), source_types=source_types
            )
            if use_vectors
            else []
        )

        rrf_k = 60.0
        scores: Dict[str, float] = {}
        items_by_id: Dict[str, EvidenceItem] = {}
        methods: Dict[str, List[str]] = {}