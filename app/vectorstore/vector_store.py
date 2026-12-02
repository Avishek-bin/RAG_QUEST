from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from langchain_core.documents import Document

from app.embeddings.embedding_model import EmbeddingModel


class FAISSVectorStore:
    """Small persistent FAISS store for LangChain Documents."""

    def __init__(self, embedding_model: EmbeddingModel) -> None:
        self.embedding_model = embedding_model
        self.index: faiss.Index | None = None
        self.documents: list[Document] = []

    @classmethod
    def from_documents(
        cls,
        documents: list[Document],
        embedding_model: EmbeddingModel,
    ) -> "FAISSVectorStore":
        store = cls(embedding_model)
        store.add_documents(documents)
        return store

    def add_documents(self, documents: list[Document]) -> None:
        if not documents:
            return

        texts = [document.page_content for document in documents]
        vectors = np.asarray(self.embedding_model.embed_documents(texts), dtype="float32")
        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)

        if self.index is None:
            self.index = faiss.IndexFlatIP(vectors.shape[1])
        elif self.index.d != vectors.shape[1]:
            raise ValueError("Embedding dimensions do not match the existing FAISS index")

        self.index.add(vectors)
        self.documents.extend(documents)

    def save_local(self, folder: str | Path) -> None:
        if self.index is None:
            raise ValueError("Cannot save an empty FAISS vector store")

        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(folder / "index.faiss"))
        payload = [
            {"page_content": document.page_content, "metadata": _json_safe(document.metadata)}
            for document in self.documents
        ]
        (folder / "documents.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def load_local(
        cls,
        folder: str | Path,
        embedding_model: EmbeddingModel,
    ) -> "FAISSVectorStore":
        folder = Path(folder)
        store = cls(embedding_model)
        store.index = faiss.read_index(str(folder / "index.faiss"))
        payload = json.loads((folder / "documents.json").read_text(encoding="utf-8"))
        store.documents = [
            Document(page_content=item["page_content"], metadata=item["metadata"])
            for item in payload
        ]
        if store.index.ntotal != len(store.documents):
            raise ValueError("FAISS index and document metadata count do not match")
        return store


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)
