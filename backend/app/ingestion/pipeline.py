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