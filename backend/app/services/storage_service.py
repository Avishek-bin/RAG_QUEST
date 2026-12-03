"""Persistent SQLite metadata, FTS5 full-text index, telemetry tables, and history store."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Dict, Iterator, List, Optional, Sequence

from app.core.config import Settings, get_settings
from app.ingestion.base import FileLoadResult, IngestedRecord
from app.models.schemas import (
    ChatHistoryItem,
    DocumentPreviewResponse,
    IngestedFileInfo,
    InvestigationResponse,
)

logger = logging.getLogger(__name__)

_HIGH_SIGNAL_LOG_KEYWORDS = (
    "DENIED",
    "PUT_BUCKET_ACL",
    "ERROR",
    "FAIL",
    "FAILED",
    "WARN",
    "WARNING",
    "CRITICAL",
    "FROZEN",
    "REJECTED",
    "OVERRIDE",
    "STRIKE",
    "DMCA",
    "FRAUD",
    "PUBLIC",
    "EXPOSED",
    "PII",
    "UNAUTHORIZED",
    "REVOKED",
    "CR-208",
    "PAY-8801",
    "EMP-040",
)


def is_high_signal_log_record(record: IngestedRecord) -> bool:
    """Select notable log records for FAISS semantic indexing while FTS5/SQL hold all rows."""
    if record.source_type.value in ("pdf", "docx", "markdown", "text", "email", "slack"):
        return True
    if record.source_type.value == "sqlite":
        return record.metadata.get("kind") == "schema"
    upper = record.content.upper()
    return any(kw in upper for kw in _HIGH_SIGNAL_LOG_KEYWORDS)


class StorageService:
    """Manages ingestion_store.db (file manifests, chunks, FTS5, telemetry, investigations)."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        settings: Settings = get_settings()
        self.db_path = db_path or settings.ingestion_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Context-managed read-write connection to the internal index store."""
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ingested_files (
                    filepath TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    record_count INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    ingested_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS document_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    filepath TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    citation TEXT NOT NULL,
                    page_number INTEGER,
                    line_number INTEGER,
                    timestamp_utc TEXT,
                    entities_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embed_in_vector INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_filepath ON document_chunks(filepath);
                CREATE INDEX IF NOT EXISTS idx_chunks_citation ON document_chunks(citation);
                CREATE INDEX IF NOT EXISTS idx_chunks_filename ON document_chunks(filename);

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    content,
                    citation,
                    entities,
                    filename,
                    source_type,
                    tokenize="unicode61 tokenchars '-_.:/@'"
                );

                CREATE TABLE IF NOT EXISTS log_gifting_events (
                    line_number INTEGER PRIMARY KEY,
                    timestamp_utc TEXT,
                    viewer_id TEXT,
                    viewer_created_at TEXT,
                    viewer_ip TEXT,
                    creator_id TEXT,
                    item_type TEXT,
                    amount_inr REAL
                );
                CREATE INDEX IF NOT EXISTS idx_gifting_creator ON log_gifting_events(creator_id);

                CREATE TABLE IF NOT EXISTS log_payment_gateway (
                    line_number INTEGER PRIMARY KEY,
                    timestamp_utc TEXT,
                    txn_id TEXT,
                    gateway_ref TEXT,
                    event_type TEXT,
                    amount_inr REAL,
                    status TEXT,
                    error_code TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_pgw_txn ON log_payment_gateway(txn_id);

                CREATE TABLE IF NOT EXISTS log_cloud_acl_audit (
                    line_number INTEGER PRIMARY KEY,
                    timestamp_utc TEXT,
                    actor_ip TEXT,
                    resource TEXT,
                    bucket_name TEXT,
                    action TEXT,
                    status TEXT,
                    details TEXT,
                    entities TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_acl_bucket ON log_cloud_acl_audit(bucket_name);
                CREATE INDEX IF NOT EXISTS idx_acl_action ON log_cloud_acl_audit(action);
                CREATE INDEX IF NOT EXISTS idx_acl_status ON log_cloud_acl_audit(status);

                CREATE TABLE IF NOT EXISTS log_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    line_number INTEGER NOT NULL,
                    timestamp_utc TEXT,
                    tag TEXT,
                    actor TEXT,
                    target TEXT,
                    ip TEXT,
                    status TEXT,
                    message TEXT NOT NULL,
                    entities TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_log_events_file ON log_events(filename);
                CREATE INDEX IF NOT EXISTS idx_log_events_actor ON log_events(actor);
                CREATE INDEX IF NOT EXISTS idx_log_events_target ON log_events(target);

                CREATE TABLE IF NOT EXISTS investigations (
                    investigation_id TEXT PRIMARY KEY,
                    question TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    evidence_count INTEGER NOT NULL,
                    citation_count INTEGER NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )

    def get_file_manifest(self) -> Dict[str, IngestedFileInfo]:
        """Return map of filepath -> IngestedFileInfo for incremental hash checks."""
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM ingested_files ORDER BY filename").fetchall()
        return {
            row["filepath"]: IngestedFileInfo(**dict(row))
            for row in rows
        }

    def list_ingested_files(self) -> List[IngestedFileInfo]:
        """Return all ingested file records ordered by source type and filename."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ingested_files ORDER BY source_type, filename"
            ).fetchall()
        return [IngestedFileInfo(**dict(row)) for row in rows]

    def count_chunks(self) -> int:
        """Return total number of stored chunks."""
        with self.connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0])

    def delete_chunks_for_filepath(self, filepath: str) -> None:
        """Remove existing chunks and FTS entries for a file prior to re-ingestion."""
        with self.connect() as conn:
            chunk_ids = [
                r[0]
                for r in conn.execute(
                    "SELECT chunk_id FROM document_chunks WHERE filepath = ?", (filepath,)
                ).fetchall()
            ]
            if chunk_ids:
                conn.executemany(
                    "DELETE FROM chunks_fts WHERE chunk_id = ?",
                    [(cid,) for cid in chunk_ids],
                )
            conn.execute("DELETE FROM document_chunks WHERE filepath = ?", (filepath,))

    def store_file_chunks(
        self,
        load_result: FileLoadResult,
        chunks: Sequence[Dict[str, Any]],
    ) -> None:
        """Persist file manifest and chunks + FTS5 rows atomically."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.connect() as conn:
            existing_ids = [
                r[0]
                for r in conn.execute(
                    "SELECT chunk_id FROM document_chunks WHERE filepath = ?",
                    (load_result.filepath,),
                ).fetchall()
            ]
            if existing_ids:
                conn.executemany(
                    "DELETE FROM chunks_fts WHERE chunk_id = ?",
                    [(cid,) for cid in existing_ids],
                )
                conn.execute(
                    "DELETE FROM document_chunks WHERE filepath = ?",
                    (load_result.filepath,),
                )

            if chunks:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO document_chunks (
                        chunk_id, source_id, filename, filepath, source_type,
                        record_id, citation, page_number, line_number, timestamp_utc,
                        entities_json, metadata_json, content, embed_in_vector
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            c["chunk_id"],
                            c["source_id"],
                            c["filename"],
                            c["filepath"],
                            c["source_type"],
                            c["record_id"],
                            c["citation"],
                            c["page_number"],
                            c["line_number"],
                            c["timestamp_utc"],
                            json.dumps(c["entities"], ensure_ascii=False),
                            json.dumps(c["metadata"], ensure_ascii=False),
                            c["content"],
                            1 if c["embed_in_vector"] else 0,
                        )
                        for c in chunks
                    ],
                )
                conn.executemany(
                    """
                    INSERT INTO chunks_fts (
                        chunk_id, content, citation, entities, filename, source_type
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            c["chunk_id"],
                            c["content"],
                            c["citation"],
                            " ".join(c["entities"]),
                            c["filename"],
                            c["source_type"],
                        )
                        for c in chunks
                    ],
                )

            conn.execute(
                """
                INSERT OR REPLACE INTO ingested_files (
                    filepath, filename, source_type, sha256,
                    record_count, chunk_count, status, error_message, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    load_result.filepath,
                    load_result.filename,
                    load_result.source_type.value,
                    load_result.sha256,
                    len(load_result.records),
                    len(chunks),
                    load_result.status,
                    load_result.error_message,
                    now_iso,
                ),
            )           

              def store_telemetry_records(self, load_result: FileLoadResult) -> int:
        """Load structured CSV/NDJSON/log records into dedicated telemetry tables."""
        fname = load_result.filename
        records = load_result.records
        if not records:
            return 0

        with self.connect() as conn:
            if fname == "gifting_events.csv":
                conn.execute("DELETE FROM log_gifting_events")
                conn.executemany(
                    """
                    INSERT INTO log_gifting_events (
                        line_number, timestamp_utc, viewer_id, viewer_created_at,
                        viewer_ip, creator_id, item_type, amount_inr
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            r.line_number,
                            r.timestamp_utc,
                            r.metadata["row"].get("viewer_id"),
                            r.metadata["row"].get("viewer_created_at"),
                            r.metadata["row"].get("viewer_ip"),
                            r.metadata["row"].get("creator_id"),
                            r.metadata["row"].get("item_type"),
                            float(r.metadata["row"].get("amount_inr") or 0.0),
                        )
                        for r in records
                    ],
                )
                return len(records)

            if fname == "payment_gateway.csv":
                conn.execute("DELETE FROM log_payment_gateway")
                conn.executemany(
                    """
                    INSERT INTO log_payment_gateway (
                        line_number, timestamp_utc, txn_id, gateway_ref,
                        event_type, amount_inr, status, error_code
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            r.line_number,
                            r.timestamp_utc,
                            r.metadata["row"].get("txn_id"),
                            r.metadata["row"].get("gateway_ref"),
                            r.metadata["row"].get("event_type"),
                            float(r.metadata["row"].get("amount_inr") or 0.0),
                            r.metadata["row"].get("status"),
                            r.metadata["row"].get("error_code") or "",
                        )
                        for r in records
                    ],
                )
                return len(records)

            if fname == "cloud_acl_audit.json":
                conn.execute("DELETE FROM log_cloud_acl_audit")
                rows_to_insert = []
                for r in records:
                    fields = r.metadata.get("fields", {})
                    resource = str(fields.get("resource", ""))
                    bucket = ""
                    if "s3://" in resource:
                        bucket = resource.split("s3://", 1)[1].split("/", 1)[0]
                    rows_to_insert.append(
                        (
                            r.line_number,
                            r.timestamp_utc,
                            fields.get("actor_ip"),
                            resource,
                            bucket,
                            fields.get("action"),
                            fields.get("status"),
                            fields.get("details"),
                            " ".join(r.entities),
                        )
                    )
                conn.executemany(
                    """
                    INSERT INTO log_cloud_acl_audit (
                        line_number, timestamp_utc, actor_ip, resource,
                        bucket_name, action, status, details, entities
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows_to_insert,
                )
                return len(rows_to_insert)

            if fname.endswith(".log"):
                conn.execute("DELETE FROM log_events WHERE filename = ?", (fname,))
                conn.executemany(
                    """
                    INSERT INTO log_events (
                        filename, line_number, timestamp_utc, tag,
                        actor, target, ip, status, message, entities
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            fname,
                            r.line_number or 0,
                            r.timestamp_utc,
                            r.metadata.get("tag"),
                            r.metadata.get("actor") or r.metadata.get("emp_id"),
                            r.metadata.get("target") or r.metadata.get("creator_id"),
                            r.metadata.get("ip"),
                            r.metadata.get("status"),
                            r.content,
                            " ".join(r.entities),
                        )
                        for r in records
                    ],
                )
                return len(records)

        return 0

    def get_vector_candidate_chunks(self) -> List[Dict[str, Any]]:
        """Fetch chunks flagged for FAISS vector embedding."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT chunk_id, source_id, filename, source_type, record_id,
                       citation, page_number, line_number, timestamp_utc,
                       entities_json, content
                FROM document_chunks
                WHERE embed_in_vector = 1
                ORDER BY chunk_id
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_chunks_by_ids(self, chunk_ids: Sequence[str]) -> Dict[str, Dict[str, Any]]:
        """Lookup chunks by primary key list."""
        if not chunk_ids:
            return {}
        placeholders = ",".join("?" for _ in chunk_ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM document_chunks WHERE chunk_id IN ({placeholders})",
                tuple(chunk_ids),
            ).fetchall()
        return {row["chunk_id"]: dict(row) for row in rows}

    def get_preview(
        self, filename: Optional[str] = None, citation: Optional[str] = None
    ) -> Optional[DocumentPreviewResponse]:
        """Retrieve a source preview by exact citation or filename."""
        with self.connect() as conn:
            row = None
            if citation:
                row = conn.execute(
                    "SELECT * FROM document_chunks WHERE citation = ? LIMIT 1",
                    (citation,),
                ).fetchone()
            if row is None and filename:
                row = conn.execute(
                    "SELECT * FROM document_chunks WHERE filename = ? ORDER BY page_number, line_number LIMIT 1",
                    (filename,),
                ).fetchone()
            if row is None:
                return None

        return DocumentPreviewResponse(
            filename=row["filename"],
            source_type=row["source_type"],
            citation=row["citation"],
            page_number=row["page_number"],
            line_number=row["line_number"],
            timestamp_utc=row["timestamp_utc"],
            entities=json.loads(row["entities_json"]),
            content=row["content"],
            metadata=json.loads(row["metadata_json"]),
        )

    def count_telemetry_rows(self) -> int:
        """Sum total rows across telemetry tables."""
        tables = (
            "log_gifting_events",
            "log_payment_gateway",
            "log_cloud_acl_audit",
            "log_events",
        )
        total = 0
        with self.connect() as conn:
            for tbl in tables:
                total += int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        return total

    def save_investigation(self, investigation: InvestigationResponse) -> None:
        """Persist an investigation and its full audit payload."""
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO investigations (
                    investigation_id, question, created_at, summary,
                    evidence_count, citation_count, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    investigation.investigation_id,
                    investigation.question,
                    investigation.created_at,
                    investigation.answer.summary,
                    len(investigation.evidence),
                    len(investigation.citations_used),
                    investigation.model_dump_json(),
                ),
            )

    def get_investigation(self, investigation_id: str) -> Optional[InvestigationResponse]:
        """Fetch a persisted investigation by ID."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM investigations WHERE investigation_id = ?",
                (investigation_id,),
            ).fetchone()
        if row is None:
            return None
        return InvestigationResponse.model_validate_json(row["payload_json"])

    def list_history(self, limit: int = 50) -> List[ChatHistoryItem]:
        """List recent investigations in reverse chronological order."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT investigation_id, question, summary, created_at,
                       evidence_count, citation_count
                FROM investigations
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [ChatHistoryItem(**dict(row)) for row in rows]
