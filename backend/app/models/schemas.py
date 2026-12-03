"""Shared Pydantic schemas for API requests, responses, evidence, and investigations."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    """Supported enterprise data source types."""

    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    TEXT = "text"
    CSV = "csv"
    EXCEL = "excel"
    JSON = "json"
    LOG = "log"
    EMAIL = "email"
    SLACK = "slack"
    SQLITE = "sqlite"


class ComponentHealth(BaseModel):
    """Health status of an individual backend subsystem."""

    status: str = Field(..., description="ok | degraded | unavailable")
    detail: Optional[str] = None


class HealthResponse(BaseModel):
    """Response schema for GET /api/health."""

    status: str = Field(..., description="Overall service status: ok | degraded")
    app_name: str
    version: str
    environment: str
    timestamp_utc: datetime
    components: Dict[str, ComponentHealth]


class FormatStats(BaseModel):
    """File count and byte size for a single file extension."""

    extension: str
    file_count: int
    total_bytes: int


class TableStats(BaseModel):
    """Row count and column count for a SQLite table."""

    table_name: str
    row_count: int
    column_count: int


class DatabaseStats(BaseModel):
    """Summary of the enterprise SQLite database."""

    db_filename: str
    size_bytes: int
    table_count: int
    total_rows: int
    tables: List[TableStats]


class DatasetStatsResponse(BaseModel):
    """Response schema for GET /api/dataset/stats."""

    dataset_path: str
    total_files: int
    total_bytes: int
    formats: List[FormatStats]
    database: DatabaseStats


class IngestRequest(BaseModel):
    """Request payload for POST /api/documents/ingest."""

    force: bool = Field(
        default=False,
        description="Re-ingest files even if their SHA-256 hash is unchanged.",
    )
    build_vectors: bool = Field(
        default=True,
        description="Whether to rebuild/update the FAISS vector index after ingestion.",
    )


class IngestedFileInfo(BaseModel):
    """Metadata summary for a single ingested dataset file."""

    filepath: str
    filename: str
    source_type: str
    sha256: str
    record_count: int
    chunk_count: int
    status: str
    error_message: Optional[str] = None
    ingested_at: str


class IngestResponse(BaseModel):
    """Response payload for POST /api/documents/ingest."""

    status: str
    files_processed: int
    files_skipped: int
    files_failed: int
    total_chunks_indexed: int
    total_vectors_indexed: int
    telemetry_rows_loaded: int
    errors: List[str] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    """Response payload for GET /api/documents."""

    total_files: int
    total_chunks: int
    total_vectors: int
    files: List[IngestedFileInfo]


class DocumentPreviewResponse(BaseModel):
    """Response payload for source preview by filename or citation."""

    filename: str
    source_type: str
    citation: str
    page_number: Optional[int] = None
    line_number: Optional[int] = None
    timestamp_utc: Optional[str] = None
    entities: List[str] = Field(default_factory=list)
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EvidenceItem(BaseModel):
    """Standardized evidence unit returned by retrieval and attached to answers."""

    evidence_id: str
    source_type: str
    source_name: str
    record_id: str
    citation: str
    page_number: Optional[int] = None
    line_number: Optional[int] = None
    timestamp_utc: Optional[str] = None
    content: str
    entities: List[str] = Field(default_factory=list)
    score: float = 0.0
    retrieval_method: str = "hybrid"


class SQLQueryResult(BaseModel):
    """Result of a read-only SQL query execution."""

    database: str
    sql: str
    columns: List[str]
    rows: List[Dict[str, Any]]
    row_count: int
    truncated: bool = False
    error: Optional[str] = None


class InvestigationStep(BaseModel):
    """Transparent progress record for one step of the investigation workflow."""

    step_number: int
    name: str
    status: str  # completed | skipped | error
    detail: str
    duration_ms: float = 0.0


class StructuredAnswer(BaseModel):
    """Evidence-backed structured final answer distinguishing confidence levels."""

    summary: str
    verified_facts: List[str] = Field(default_factory=list)
    supporting_evidence: List[str] = Field(default_factory=list)
    calculations: List[str] = Field(default_factory=list)
    inferences: List[str] = Field(default_factory=list)
    unknown_information: List[str] = Field(default_factory=list)
    conflicts_detected: List[str] = Field(default_factory=list)


class CitationValidationReport(BaseModel):
    """Verification report ensuring all answer citations match retrieved evidence."""

    total_citations_in_answer: int
    verified_citations: List[str] = Field(default_factory=list)
    unverified_citations_removed: List[str] = Field(default_factory=list)
    citation_accuracy: float = 1.0


class ChatRequest(BaseModel):
    """Request payload for POST /api/chat and POST /api/investigations."""

    question: str = Field(..., min_length=3, max_length=2000)
    top_k: int = Field(default=12, ge=3, le=30)
    include_sql: bool = True


class InvestigationResponse(BaseModel):
    """Full structured investigation result."""

    investigation_id: str
    question: str
    created_at: str
    extracted_entities: List[str] = Field(default_factory=list)
    resolved_entities: Dict[str, Any] = Field(default_factory=dict)
    plan_tools: List[str] = Field(default_factory=list)
    steps: List[InvestigationStep] = Field(default_factory=list)
    answer: StructuredAnswer
    citations_used: List[str] = Field(default_factory=list)
    citation_validation: CitationValidationReport
    evidence: List[EvidenceItem] = Field(default_factory=list)
    sql_results: List[SQLQueryResult] = Field(default_factory=list)


class ChatHistoryItem(BaseModel):
    """Compact summary item for GET /api/chat/history."""

    investigation_id: str
    question: str
    summary: str
    created_at: str
    evidence_count: int
    citation_count: int
