"""Document ingestion, listing, and source preview endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.config import Settings, get_settings
from app.ingestion.pipeline import IngestionPipeline
from app.models.schemas import (
    DocumentListResponse,
    DocumentPreviewResponse,
    IngestRequest,
    IngestResponse,
)
from app.retrieval.vector_search import VectorSearchService
from app.services.storage_service import StorageService

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/ingest", response_model=IngestResponse, summary="Run incremental dataset ingestion")
def ingest_documents(
    payload: IngestRequest = IngestRequest(),
    settings: Settings = Depends(get_settings),
) -> IngestResponse:
    """Ingest changed dataset files into FTS5, telemetry tables, and FAISS."""
    pipeline = IngestionPipeline(settings=settings)
    return pipeline.run(force=payload.force, build_vectors=payload.build_vectors)


@router.get("", response_model=DocumentListResponse, summary="List ingested files and index counts")
def list_documents(settings: Settings = Depends(get_settings)) -> DocumentListResponse:
    """Return ingestion status for all tracked dataset files."""
    storage = StorageService(settings.ingestion_db_path)
    vec_svc = VectorSearchService(index_dir=settings.faiss_index_dir, storage=storage)
    files = storage.list_ingested_files()
    return DocumentListResponse(
        total_files=len(files),
        total_chunks=storage.count_chunks(),
        total_vectors=vec_svc.vector_count(),
        files=files,
    )


@router.get(
    "/preview",
    response_model=DocumentPreviewResponse,
    summary="Preview extracted content for a file or citation",
)
def preview_document(
    citation: Optional[str] = Query(default=None),
    filename: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
) -> DocumentPreviewResponse:
    """Return stored content and metadata for a specific citation or filename."""
    if not citation and not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'citation' or 'filename'.",
        )
    storage = StorageService(settings.ingestion_db_path)
    preview = storage.get_preview(filename=filename, citation=citation)
    if preview is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Matching document record not found. Run ingestion first.",
        )
    return preview
