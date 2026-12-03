"""JSON and NDJSON log loader (e.g., cloud_acl_audit.json)."""

import json
import logging
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

from app.ingestion.base import FileLoadResult, IngestedRecord, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)


def _flatten(value: Any, prefix: str = "") -> Iterator[Tuple[str, Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            yield from _flatten(child, child_prefix)
    elif isinstance(value, list):
        for idx, child in enumerate(value):
            yield from _flatten(child, f"{prefix}[{idx}]")
    else:
        yield prefix, value


def _record_to_ingested(
    file_path: Path, line_number: int, record: Dict[str, Any]
) -> IngestedRecord:
    fields = dict(_flatten(record))
    content = " | ".join(f"{k}={v}" for k, v in fields.items() if v is not None and v != "")
    timestamp = record.get("timestamp_utc") or record.get("timestamp")
    return IngestedRecord(
        source_id=f"json:{file_path.name}:{line_number}",
        filename=file_path.name,
        filepath=str(file_path),
        source_type=SourceType.JSON,
        content=content,
        citation=f"[LOG: {file_path.name}:{line_number}]",
        record_id=f"{file_path.name}:{line_number}",
        line_number=line_number,
        timestamp_utc=str(timestamp) if timestamp else None,
        metadata={"fields": fields},
    ).ensure_entities()


def load_json_file(file_path: Path) -> FileLoadResult:
    """Load either NDJSON (one object per line) or a JSON array/object file."""
    sha256 = compute_sha256(file_path)
    records: List[IngestedRecord] = []

    try:
        raw_text = file_path.read_text(encoding="utf-8", errors="replace").strip()
        if not raw_text:
            return FileLoadResult(
                filename=file_path.name,
                filepath=str(file_path),
                source_type=SourceType.JSON,
                sha256=sha256,
                status="ok",
                records=[],
            )

        if raw_text.startswith("["):
            parsed = json.loads(raw_text)
            for idx, item in enumerate(parsed, start=1):
                if isinstance(item, dict):
                    records.append(_record_to_ingested(file_path, idx, item))
        else:
            for line_number, line in enumerate(raw_text.splitlines(), start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                item = json.loads(stripped)
                if isinstance(item, dict):
                    records.append(_record_to_ingested(file_path, line_number, item))

        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.JSON,
            sha256=sha256,
            status="ok",
            records=records,
        )
    except Exception as exc:
        logger.warning("Failed to parse JSON %s: %s", file_path, exc)
        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.JSON,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )

        def load_json_logs(folder: Path) -> List[FileLoadResult]:
    """Load all .json log files in the given folder."""
    if not folder.is_dir():
        return []
    return [load_json_file(path) for path in sorted(folder.glob("*.json"))]