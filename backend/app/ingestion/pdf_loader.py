"""Page-preserving PDF loader built on PyMuPDF."""

import logging
from pathlib import Path
from typing import List

import pymupdf

from app.ingestion.base import FileLoadResult, IngestedRecord, clean_text, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)


def load_pdf_file(file_path: Path) -> FileLoadResult:
    """Extract text page-by-page from a single PDF file with [DOC: file#pN] citations."""
    sha256 = compute_sha256(file_path)
    records: List[IngestedRecord] = []

    try:
        with pymupdf.open(file_path) as doc:
            total_pages = len(doc)
            for page_idx in range(total_pages):
                page_number = page_idx + 1
                raw_text = doc[page_idx].get_text("text") or ""
                content = clean_text(raw_text)
                if not content:
                    continue
                citation = f"[DOC: {file_path.name}#p{page_number}]"
                record = IngestedRecord(
                    source_id=f"pdf:{file_path.name}:p{page_number}",
                    filename=file_path.name,
                    filepath=str(file_path),
                    source_type=SourceType.PDF,
                    content=content,
                    citation=citation,
                    record_id=f"{file_path.name}#p{page_number}",
                    page_number=page_number,
                    metadata={"total_pages": total_pages},
                ).ensure_entities()
                records.append(record)

        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.PDF,
            sha256=sha256,
            status="ok",
            records=records,
        )
    except Exception as exc:
        logger.warning("Failed to parse PDF %s: %s", file_path, exc)
        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.PDF,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )

def load_pdfs(folder: Path) -> List[FileLoadResult]:
    """Load all PDF files inside a directory."""
    if not folder.is_dir():
        return []
    return [load_pdf_file(path) for path in sorted(folder.glob("*.pdf"))]