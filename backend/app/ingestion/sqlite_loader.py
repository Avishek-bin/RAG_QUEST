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