"""Shared ingestion data structures, entity extraction, and file hashing helpers."""

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from app.models.schemas import SourceType


ENTITY_PATTERNS: Dict[str, re.Pattern[str]] = {
    "employee_id": re.compile(r"\bEMP-\d{3,4}\b"),
    "creator_id": re.compile(r"\bCR-\d{3,4}\b"),
    "payout_id": re.compile(r"\bPAY-\d{4,6}\b"),
    "agency_id": re.compile(r"\bAG-\d{2,4}\b"),
    "project_id": re.compile(r"\bPRJ-\d{2,4}\b"),
    "incident_id": re.compile(r"\bINC-\d{4}-\d{3}\b"),
    "txn_id": re.compile(r"\bTXN-\d{4,6}\b"),
    "strike_id": re.compile(r"\bSTR-\d{3,5}\b"),
    "override_id": re.compile(r"\bOVR-\d{3,5}\b"),
    "email_id": re.compile(r"\bEM-\d{4}\b"),
    "slack_id": re.compile(r"\bSL-\d{4}\b"),
    "viewer_id": re.compile(r"\bVWR-\d{4}\b"),
    "s3_resource": re.compile(r"s3://[A-Za-z0-9._-]+(?:/[^\s,\"'\]]*)?"),
    "s3_bucket": re.compile(r"\bmwi-[a-z0-9-]+\b"),
    "email_address": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "ip_address": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
}

def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file using streaming chunks."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clean_text(text: str) -> str:
    """Normalize whitespace and strip null bytes while preserving line breaks."""
    cleaned = text.replace("\x00", "")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def extract_entities(text: str) -> List[str]:
    """Extract sorted, deduplicated business entity identifiers from text."""
    found: set[str] = set()
    for name, pattern in ENTITY_PATTERNS.items():
        for match in pattern.findall(text):
            found.add(match)
            if name == "s3_resource":
                # Also index the standalone bucket name for exact bucket queries.
                bucket = match.split("s3://", 1)[1].split("/", 1)[0]
                if bucket:
                    found.add(bucket)
    return sorted(found)


@dataclass(slots=True)
class IngestedRecord:
    """Normalized record emitted by any multi-format ingestion loader."""

    source_id: str
    filename: str
    filepath: str
    source_type: SourceType
    content: str
    citation: str
    record_id: str
    page_number: Optional[int] = None
    line_number: Optional[int] = None
    timestamp_utc: Optional[str] = None
    entities: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    parsing_status: str = "ok"

    def ensure_entities(self) -> "IngestedRecord":
        """Populate entities from content + metadata values if not already set."""
        if not self.entities:
            combined = self.content
            if self.metadata:
                meta_text = " ".join(str(v) for v in self.metadata.values() if v is not None)
                combined = f"{combined}\n{meta_text}"
            self.entities = extract_entities(combined)
        return self


@dataclass(slots=True)
class FileLoadResult:
    """Outcome of loading a single file, including partial/error status."""

    filename: str
    filepath: str
    source_type: SourceType
    sha256: str
    status: str  # ok | error
    records: List[IngestedRecord] = field(default_factory=list)
    error_message: Optional[str] = None