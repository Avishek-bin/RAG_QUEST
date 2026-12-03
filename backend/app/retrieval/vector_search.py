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