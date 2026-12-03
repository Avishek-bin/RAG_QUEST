"""Read-only SQLite schema inspector and record loader for mwi_enterprise.db."""

from dataclasses import dataclass
import logging
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional

from app.ingestion.base import FileLoadResult, IngestedRecord, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class TableSchemaInfo:
    """Introspected metadata for a SQLite table."""

    table_name: str
    primary_key: Optional[str]
    columns: List[Dict[str, Any]]
    foreign_keys: List[Dict[str, str]]
    row_count: int
    ddl: str


def inspect_sqlite_schema(db_path: Path) -> List[TableSchemaInfo]:
    """Inspect all tables, columns, primary keys, and foreign keys in read-only mode."""
    uri = f"file:{db_path.as_posix()}?mode=ro"
    schemas: List[TableSchemaInfo] = []

    with sqlite3.connect(uri, uri=True, timeout=5.0) as conn:
        tables = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()

        for table_name, ddl in tables:
            col_rows = conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
            columns = []
            primary_key: Optional[str] = None
            for cid, name, col_type, notnull, default_val, is_pk in col_rows:
                columns.append(
                    {
                        "name": name,
                        "type": col_type,
                        "notnull": bool(notnull),
                        "is_pk": bool(is_pk),
                    }
                )
                if is_pk and primary_key is None:
                    primary_key = name

            fk_rows = conn.execute(f'PRAGMA foreign_key_list("{table_name}")').fetchall()
            foreign_keys = [
                {
                    "from_column": fk[3],
                    "to_table": fk[2],
                    "to_column": fk[4],
                }
                for fk in fk_rows
            ]

            row_count = conn.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
            schemas.append(
                TableSchemaInfo(
                    table_name=table_name,
                    primary_key=primary_key,
                    columns=columns,
                    foreign_keys=foreign_keys,
                    row_count=row_count,
                    ddl=ddl or "",
                )
            )
    return schemas


    
def load_sqlite_records(
    db_path: Path, include_rows: bool = True
) -> FileLoadResult:
    """Produce schema summary records and optionally row-level records with [SQL: table:pk]."""
    sha256 = compute_sha256(db_path)
    records: List[IngestedRecord] = []

    try:
        schemas = inspect_sqlite_schema(db_path)
        for schema in schemas:
            fk_desc = ", ".join(
                f"{fk['from_column']}->{fk['to_table']}.{fk['to_column']}"
                for fk in schema.foreign_keys
            ) or "none"
            col_desc = ", ".join(f"{c['name']} ({c['type']})" for c in schema.columns)
            records.append(
                IngestedRecord(
                    source_id=f"sqlite:schema:{schema.table_name}",
                    filename=db_path.name,
                    filepath=str(db_path),
                    source_type=SourceType.SQLITE,
                    content=(
                        f"SQLite Table `{schema.table_name}` ({schema.row_count} rows, "
                        f"PK={schema.primary_key})\nColumns: {col_desc}\nForeign Keys: {fk_desc}"
                    ),
                    citation=f"[SQL: {schema.table_name}:schema]",
                    record_id=f"{schema.table_name}:schema",
                    metadata={
                        "kind": "schema",
                        "table": schema.table_name,
                        "primary_key": schema.primary_key,
                        "row_count": schema.row_count,
                        "foreign_keys": schema.foreign_keys,
                    },
                )
            )

        if include_rows:
            uri = f"file:{db_path.as_posix()}?mode=ro"
            with sqlite3.connect(uri, uri=True, timeout=5.0) as conn:
                conn.row_factory = sqlite3.Row
                for schema in schemas:
                    pk_col = schema.primary_key
                    rows = conn.execute(f'SELECT * FROM "{schema.table_name}"').fetchall()
                    for idx, row in enumerate(rows, start=1):
                        row_dict = dict(row)
                        pk_val = str(row_dict[pk_col]) if pk_col and pk_col in row_dict else str(idx)
                        content = f"Table={schema.table_name} | " + " | ".join(
                            f"{k}={v}" for k, v in row_dict.items() if v is not None
                        )
                        ts = (
                            row_dict.get("paid_at")
                            or row_dict.get("created_at")
                            or row_dict.get("detected_at")
                            or row_dict.get("issued_at")
                            or row_dict.get("updated_at")
                        )
                        records.append(
                            IngestedRecord(
                                source_id=f"sqlite:{schema.table_name}:{pk_val}",
                                filename=db_path.name,
                                filepath=str(db_path),
                                source_type=SourceType.SQLITE,
                                content=content,
                                citation=f"[SQL: {schema.table_name}:{pk_val}]",
                                record_id=f"{schema.table_name}:{pk_val}",
                                timestamp_utc=str(ts) if ts else None,
                                metadata={"kind": "row", "table": schema.table_name, "row": row_dict},
                            ).ensure_entities()
                        )

        return FileLoadResult(
            filename=db_path.name,
            filepath=str(db_path),
            source_type=SourceType.SQLITE,
            sha256=sha256,
            status="ok",
            records=records,
        )
    except Exception as exc:
        logger.warning("Failed to inspect SQLite DB %s: %s", db_path, exc)
        return FileLoadResult(
            filename=db_path.name,
            filepath=str(db_path),
            source_type=SourceType.SQLITE,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )
