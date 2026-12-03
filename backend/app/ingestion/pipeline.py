"""Incremental multi-format ingestion pipeline and chunker."""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import Settings, get_settings
from app.core.exceptions import DatasetNotFoundError
from app.ingestion.base import FileLoadResult, IngestedRecord, extract_entities
from app.ingestion.csv_loader import load_tabular_files
from app.ingestion.docx_md_loader import load_other_documents, load_text_doc_file
from app.ingestion.email_loader import load_emails
from app.ingestion.json_loader import load_json_logs
from app.ingestion.log_loader import load_logs
from app.ingestion.pdf_loader import load_pdfs
from app.ingestion.slack_loader import load_slack
from app.ingestion.sqlite_loader import load_sqlite_records
from app.models.schemas import IngestResponse
from app.retrieval.vector_search import VectorSearchService
from app.services.storage_service import StorageService, is_high_signal_log_record

logger = logging.getLogger(__name__)


def split_text_chunks(
    text: str, chunk_size: int = 900, chunk_overlap: int = 150
) -> List[str]:
    """Split long document text on paragraph/line boundaries with overlap."""
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            split_at = text.rfind("\n", start + chunk_size // 2, end)
            if split_at == -1:
                split_at = text.rfind(" ", start + chunk_size // 2, end)
            if split_at > start:
                end = split_at
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(end - chunk_overlap, start + 1)
    return chunks


def _record_to_chunks(
    record: IngestedRecord, chunk_size: int, chunk_overlap: int
) -> List[Dict[str, Any]]:
    should_split = record.source_type.value in ("pdf", "docx", "markdown", "text")
    embed_flag = is_high_signal_log_record(record)
    parts = (
        split_text_chunks(record.content, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        if should_split
        else [record.content]
    )

    out: List[Dict[str, Any]] = []
    for idx, part in enumerate(parts):
        chunk_id = (
            f"{record.source_id}:c{idx}" if len(parts) > 1 else record.source_id
        )
        entities = record.entities if len(parts) == 1 else extract_entities(part)
        out.append(
            {
                "chunk_id": chunk_id,
                "source_id": record.source_id,
                "filename": record.filename,
                "filepath": record.filepath,
                "source_type": record.source_type.value,
                "record_id": record.record_id,
                "citation": record.citation,
                "page_number": record.page_number,
                "line_number": record.line_number,
                "timestamp_utc": record.timestamp_utc,
                "entities": entities,
                "metadata": record.metadata,
                "content": part,
                "embed_in_vector": embed_flag,
            }
        )
    return out


    class IngestionPipeline:
    """Coordinates hash-checked multi-format loading, FTS5/telemetry storage, and FAISS build."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        storage: Optional[StorageService] = None,
        vector_service: Optional[VectorSearchService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.storage = storage or StorageService(self.settings.ingestion_db_path)
        self.vector_service = vector_service

    def _collect_load_results(self) -> List[FileLoadResult]:
        ds: Path = self.settings.dataset_dir
        results: List[FileLoadResult] = []
        results.extend(load_pdfs(ds / "documents"))
        results.extend(load_other_documents(ds / "documents"))
        if (ds / "README.md").is_file():
            results.append(load_text_doc_file(ds / "README.md"))
        results.extend(load_emails(ds / "emails"))
        results.extend(load_slack(ds / "slack"))
        results.extend(load_tabular_files(ds / "logs"))
        results.extend(load_json_logs(ds / "logs"))
        results.extend(load_logs(ds / "logs"))
        if self.settings.sqlite_db_path.is_file():
            results.append(load_sqlite_records(self.settings.sqlite_db_path, include_rows=True))
        return results

    def run(self, force: bool = False, build_vectors: bool = True) -> IngestResponse:
        """Ingest changed dataset files incrementally and optionally rebuild FAISS vectors."""
        if not self.settings.dataset_dir.is_dir():
            raise DatasetNotFoundError(
                "Dataset directory not found", detail=str(self.settings.dataset_dir)
            )

        manifest = self.storage.get_file_manifest()
        load_results = self._collect_load_results()

        files_processed = 0
        files_skipped = 0
        files_failed = 0
        telemetry_loaded = 0
        errors: List[str] = []


        for result in load_results:
            prev = manifest.get(result.filepath)
            if (
                not force
                and prev is not None
                and prev.status == "ok"
                and prev.sha256 == result.sha256
            ):
                files_skipped += 1
                continue

            if result.status != "ok":
                files_failed += 1
                if result.error_message:
                    errors.append(f"{result.filename}: {result.error_message}")
                self.storage.store_file_chunks(result, [])
                continue

            chunks: List[Dict[str, Any]] = []
            for rec in result.records:
                chunks.extend(
                    _record_to_chunks(
                        rec,
                        chunk_size=self.settings.chunk_size,
                        chunk_overlap=self.settings.chunk_overlap,
                    )
                )

            self.storage.store_file_chunks(result, chunks)
            telemetry_loaded += self.storage.store_telemetry_records(result)
            files_processed += 1

        total_vectors = 0
        if build_vectors:
            vec_svc = self.vector_service or VectorSearchService(
                index_dir=self.settings.faiss_index_dir,
                storage=self.storage,
            )
            if files_processed > 0 or vec_svc.vector_count() == 0 or force:
                total_vectors = vec_svc.rebuild_index()
            else:
                total_vectors = vec_svc.vector_count()

        return IngestResponse(
            status="ok" if files_failed == 0 else "partial",
            files_processed=files_processed,
            files_skipped=files_skipped,
            files_failed=files_failed,
            total_chunks_indexed=self.storage.count_chunks(),
            total_vectors_indexed=total_vectors,
            telemetry_rows_loaded=self.storage.count_telemetry_rows(),
            errors=errors,
        )
