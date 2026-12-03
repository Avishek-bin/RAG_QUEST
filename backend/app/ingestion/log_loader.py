"""Hybrid plaintext log loader supporting key-value tagged lines and syslog lines."""

import logging
from pathlib import Path
import re
from typing import Dict, List, Optional

from app.ingestion.base import FileLoadResult, IngestedRecord, clean_text, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)

_TIMESTAMP_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(.*)$")
_TAG_RE = re.compile(r"^\[([A-Z0-9_-]+)\]\s+(.*)$")
_KV_RE = re.compile(r"([A-Za-z0-9_]+)=([^\s]+)")


def parse_log_line(line: str) -> Dict[str, Optional[str]]:
    """Parse timestamp, optional [TAG], and key=value pairs from a mixed-format log line."""
    ts: Optional[str] = None
    rest = line.strip()
    ts_match = _TIMESTAMP_RE.match(rest)
    if ts_match:
        ts = ts_match.group(1)
        rest = ts_match.group(2)

    tag: Optional[str] = None
    tag_match = _TAG_RE.match(rest)
    if tag_match:
        tag = tag_match.group(1)
        kv_part = tag_match.group(2)
        kv_pairs = dict(_KV_RE.findall(kv_part))
    else:
        kv_pairs = dict(_KV_RE.findall(rest))

    result: Dict[str, Optional[str]] = {"timestamp_utc": ts, "tag": tag}
    result.update(kv_pairs)
    return result


def load_log_file(file_path: Path) -> FileLoadResult:
    """Load a .log file line-by-line preserving exact line numbers."""
    sha256 = compute_sha256(file_path)
    records: List[IngestedRecord] = []

    try:
        lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        for line_number, raw_line in enumerate(lines, start=1):
            cleaned = clean_text(raw_line)
            if not cleaned:
                continue
            parsed = parse_log_line(cleaned)
            record = IngestedRecord(
                source_id=f"log:{file_path.name}:{line_number}",
                filename=file_path.name,
                filepath=str(file_path),
                source_type=SourceType.LOG,
                content=cleaned,
                citation=f"[LOG: {file_path.name}:{line_number}]",
                record_id=f"{file_path.name}:{line_number}",
                line_number=line_number,
                timestamp_utc=parsed.get("timestamp_utc"),
                metadata=parsed,
            ).ensure_entities()
            records.append(record)

        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.LOG,
            sha256=sha256,
            status="ok",
            records=records,
        )
    except Exception as exc:
        logger.warning("Failed to parse log %s: %s", file_path, exc)
        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.LOG,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )


def load_logs(folder: Path) -> List[FileLoadResult]:
    """Load all .log files inside a directory."""
    if not folder.is_dir():
        return []
    return [load_log_file(path) for path in sorted(folder.glob("*.log"))]
