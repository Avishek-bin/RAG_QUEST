from __future__ import annotations

import numpy as np
from langchain_core.documents import Document

from app.vectorstore.vector_store import FAISSVectorStore


class FAISSMMRRetriever:
    """MMR retriever operating on an initialized FAISS vector store."""

    def __init__(self, vector_store: FAISSVectorStore) -> None:
        self.vector_store = vector_store

    def max_marginal_relevance_search(
        self,
        query: str,
        k: int = 4,
        fetch_k: int = 20,
        lambda_mult: float = 0.5,
    ) -> list[Document]:
        if self.vector_store.index is None or not self.vector_store.documents:
            return []
        if k <= 0:
            return []
        if not 0 <= lambda_mult <= 1:
            raise ValueError("lambda_mult must be between 0 and 1")

        query_vector = np.asarray(
            self.vector_store.embedding_model.embed_query(query),
            dtype="float32",
        )
        candidate_count = min(max(fetch_k, k), len(self.vector_store.documents))
        scores, indices = self.vector_store.index.search(
            query_vector.reshape(1, -1), candidate_count
        )
        candidate_indices = [int(index) for index in indices[0] if index != -1]
        candidate_vectors = np.asarray(
            [self._vector_for_index(index) for index in candidate_indices],
            dtype="float32",
        )

        selected_positions: list[int] = []
        while candidate_indices and len(selected_positions) < min(k, len(candidate_indices)):
            if not selected_positions:
                selected_position = int(np.argmax(scores[0][: len(candidate_indices)]))
            else:
                selected_vectors = candidate_vectors[selected_positions]
                relevance = candidate_vectors @ query_vector
                diversity = candidate_vectors @ selected_vectors.T
                max_diversity = diversity.max(axis=1)
                mmr_scores = lambda_mult * relevance - (1 - lambda_mult) * max_diversity
                mmr_scores[selected_positions] = -np.inf
                selected_position = int(np.argmax(mmr_scores))
            selected_positions.append(selected_position)

        results = []
        for position in selected_positions:
            index = candidate_indices[position]
            document = self.vector_store.documents[index]
            metadata = dict(document.metadata)
            metadata["similarity_score"] = float(scores[0][position])
            metadata["retrieval"] = "mmr"
            results.append(Document(page_content=document.page_content, metadata=metadata))
        return results

    def _vector_for_index(self, index: int) -> np.ndarray:
        return np.asarray(self.vector_store.index.reconstruct(index), dtype="float32")
