"""FAISS IndexFlatIP vector store with Maximal Marginal Relevance (MMR) retrieval."""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import faiss
import numpy as np

from app.core.config import get_settings
from app.models.schemas import EvidenceItem
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)


class VectorSearchService:
    """Manages FAISS IndexFlatIP persistence and MMR semantic search."""

    def __init__(
        self,
        index_dir: Optional[Path] = None,
        storage: Optional[StorageService] = None,
        embedder: Optional[EmbeddingService] = None,
    ) -> None:
        settings = get_settings()
        self.index_dir = index_dir or settings.faiss_index_dir
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "index.faiss"
        self.ids_path = self.index_dir / "chunk_ids.json"
        self.storage = storage or StorageService()
        self.embedder = embedder or get_embedding_service()
        self._index: Optional[faiss.IndexFlatIP] = None
        self._chunk_ids: List[str] = []

    def _load_if_present(self) -> bool:
        if self._index is not None and self._chunk_ids:
            return True
        if self.index_path.is_file() and self.ids_path.is_file():
            self._index = faiss.read_index(str(self.index_path))
            self._chunk_ids = json.loads(self.ids_path.read_text(encoding="utf-8"))
            return True
        return False

    def vector_count(self) -> int:
        """Return number of vectors currently indexed."""
        if self._load_if_present() and self._index is not None:
            return int(self._index.ntotal)
        return 0

    def rebuild_index(self) -> int:
        """Embed all vector-candidate chunks in storage and persist FAISS IndexFlatIP."""
        candidates = self.storage.get_vector_candidate_chunks()
        if not candidates:
            self._index = faiss.IndexFlatIP(self.embedder.dimension)
            self._chunk_ids = []
            faiss.write_index(self._index, str(self.index_path))
            self.ids_path.write_text("[]", encoding="utf-8")
            return 0

        texts = [c["content"] for c in candidates]
        vectors = self.embedder.embed_texts(texts)
        dim = int(vectors.shape[1])

        index = faiss.IndexFlatIP(dim)
        index.add(vectors)
        chunk_ids = [c["chunk_id"] for c in candidates]

        faiss.write_index(index, str(self.index_path))
        self.ids_path.write_text(json.dumps(chunk_ids), encoding="utf-8")

        self._index = index
        self._chunk_ids = chunk_ids
        logger.info("Built FAISS IndexFlatIP with %d vectors (dim=%d)", index.ntotal, dim)
        return int(index.ntotal)

        def _mmr_select(
        self,
        query_vec: np.ndarray,
        candidate_indices: Sequence[int],
        top_k: int,
        lambda_mult: float = 0.7,
    ) -> List[tuple[int, float]]:
        """Select top_k indices balancing query similarity and inter-document diversity."""
        assert self._index is not None
        if not candidate_indices:
            return []

        cand_vecs = np.vstack([self._index.reconstruct(int(idx)) for idx in candidate_indices])
        q_vec = query_vec.reshape(-1)
        sim_to_query = cand_vecs @ q_vec

        selected_local: List[int] = []
        remaining = list(range(len(candidate_indices)))

        while remaining and len(selected_local) < top_k:
            if not selected_local:
                best_local = max(remaining, key=lambda i: float(sim_to_query[i]))
            else:
                selected_mat = cand_vecs[selected_local]
                best_local = max(
                    remaining,
                    key=lambda i: (
                        lambda_mult * float(sim_to_query[i])
                        - (1.0 - lambda_mult) * float(np.max(selected_mat @ cand_vecs[i]))
                    ),
                )
            selected_local.append(best_local)
            remaining.remove(best_local)

        return [
            (int(candidate_indices[local_idx]), float(sim_to_query[local_idx]))
            for local_idx in selected_local
        ]

    def search(
        self,
        query: str,
        top_k: int = 10,
        fetch_k: int = 35,
        source_types: Optional[Sequence[str]] = None,
    ) -> List[EvidenceItem]:
        """Run semantic search with FAISS IndexFlatIP and MMR re-ranking."""
        if not self._load_if_present() or self._index is None or self._index.ntotal == 0:
            return []

        query_vec = self.embedder.embed_query(query)
        actual_fetch = min(max(fetch_k, top_k), int(self._index.ntotal))
        scores, indices = self._index.search(query_vec, actual_fetch)

        valid_indices = [int(i) for i in indices[0] if 0 <= i < len(self._chunk_ids)]
        if not valid_indices:
            return []

        selected = self._mmr_select(query_vec, valid_indices, top_k=actual_fetch)
        selected_chunk_ids = [self._chunk_ids[idx] for idx, _ in selected]
        chunk_map: Dict[str, Dict[str, Any]] = self.storage.get_chunks_by_ids(selected_chunk_ids)

        results: List[EvidenceItem] = []
        for idx, sim_score in selected:
            cid = self._chunk_ids[idx]
            row = chunk_map.get(cid)
            if not row:
                continue
            if source_types and row["source_type"] not in source_types:
                continue
            results.append(
                EvidenceItem(
                    evidence_id=cid,
                    source_type=row["source_type"],
                    source_name=row["filename"],
                    record_id=row["record_id"],
                    citation=row["citation"],
                    page_number=row["page_number"],
                    line_number=row["line_number"],
                    timestamp_utc=row["timestamp_utc"],
                    content=row["content"],
                    entities=json.loads(row["entities_json"]),
                    score=round(max(sim_score, 0.0), 4),
                    retrieval_method="vector_mmr",
                )
            )
            if len(results) >= top_k:
                break
        return results
