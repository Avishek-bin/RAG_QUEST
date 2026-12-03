"""Loader for DOCX (paragraphs + tables), Markdown (.md), and text (.txt) documents."""

import logging
from pathlib import Path
from typing import List
import xml.etree.ElementTree as ET
import zipfile

from app.ingestion.base import FileLoadResult, IngestedRecord, clean_text, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _extract_paragraph_text(element: ET.Element) -> str:
    return "".join(node.text or "" for node in element.iter(f"{_W_NS}t")).strip()


def _extract_table_lines(table: ET.Element) -> List[str]:
    rows: List[str] = []
    for row in table.findall(f".//{_W_NS}tr"):
        cells: List[str] = []
        for cell in row.findall(f"./{_W_NS}tc"):
            cell_parts = [
                _extract_paragraph_text(p)
                for p in cell.findall(f".//{_W_NS}p")
            ]
            cell_text = " ".join(part for part in cell_parts if part)
            cells.append(cell_text)
        if any(cells):
            rows.append(" | ".join(cells))
    return rows


def load_docx_file(file_path: Path) -> FileLoadResult:
    """Extract ordered paragraphs and tables from a DOCX file via word/document.xml."""
    sha256 = compute_sha256(file_path)
    try:
        with zipfile.ZipFile(file_path) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))

        body = root.find(f"{_W_NS}body")
        if body is None:
            raise ValueError("Missing word/document.xml body element")

        blocks: List[str] = []
        table_count = 0
        for child in body:
            if child.tag == f"{_W_NS}p":
                text = _extract_paragraph_text(child)
                if text:
                    blocks.append(text)
            elif child.tag == f"{_W_NS}tbl":
                table_rows = _extract_table_lines(child)
                if table_rows:
                    table_count += 1
                    blocks.append(
                        f"[Table {table_count}]\n" + "\n".join(table_rows)
                    )

        full_text = clean_text("\n\n".join(blocks))
        record = IngestedRecord(
            source_id=f"docx:{file_path.name}:sec1",
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.DOCX,
            content=full_text,
            citation=f"[DOC: {file_path.name}#sec1]",
            record_id=f"{file_path.name}#sec1",
            metadata={"table_count": table_count},
        ).ensure_entities()

        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.DOCX,
            sha256=sha256,
            status="ok",
            records=[record] if full_text else [],
        )
    except Exception as exc:
        logger.warning("Failed to parse DOCX %s: %s", file_path, exc)
        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.DOCX,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )


        def load_text_doc_file(file_path: Path) -> FileLoadResult:
    """Load Markdown (.md) or plain text (.txt) files preserving line ranges."""
    sha256 = compute_sha256(file_path)
    source_type = (
        SourceType.MARKDOWN if file_path.suffix.lower() == ".md" else SourceType.TEXT
    )
    try:
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        lines = raw.splitlines()
        content = clean_text(raw)
        if not content:
            return FileLoadResult(
                filename=file_path.name,
                filepath=str(file_path),
                source_type=source_type,
                sha256=sha256,
                status="ok",
                records=[],
            )

        end_line = max(len(lines), 1)
        citation = f"[DOC: {file_path.name}#L1-L{end_line}]"
        record = IngestedRecord(
            source_id=f"doc:{file_path.name}:L1-{end_line}",
            filename=file_path.name,
            filepath=str(file_path),
            source_type=source_type,
            content=content,
            citation=citation,
            record_id=f"{file_path.name}#L1-L{end_line}",
            line_number=1,
            metadata={"line_count": len(lines)},
        ).ensure_entities()

        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=source_type,
            sha256=sha256,
            status="ok",
            records=[record],
        )
    except Exception as exc:
        logger.warning("Failed to parse text/markdown %s: %s", file_path, exc)
        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=source_type,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )


        
def load_other_documents(folder: Path) -> List[FileLoadResult]:
    """Load all .docx, .md, and .txt files in the documents directory."""
    if not folder.is_dir():
        return []
    results: List[FileLoadResult] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".docx":
            results.append(load_docx_file(path))
        elif suffix in (".md", ".txt"):
            results.append(load_text_doc_file(path))
    return results
