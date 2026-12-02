from __future__ import annotations

from collections.abc import Iterable

from sentence_transformers import SentenceTransformer


class EmbeddingModel:
    """Sentence-transformer embeddings backed by all-MiniLM-L6-v2."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def embed_documents(self, documents: Iterable[str]):
        texts = list(documents)
        return self.model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

    def embed_query(self, query: str):
        return self.model.encode(
            query,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
