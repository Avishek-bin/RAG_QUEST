"""Controlled read-only SQL execution layer for enterprise and telemetry databases."""

import logging
from pathlib import Path
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional, Sequence, Set

from app.core.config import get_settings
from app.core.exceptions import SQLSecurityError
from app.ingestion.sqlite_loader import inspect_sqlite_schema
from app.models.schemas import SQLQueryResult

logger = logging.getLogger(__name__)

ENTERPRISE_TABLES: Set[str] = {
    "agencies",
    "channel_status",
    "creators",
    "dmca_strikes",
    "employees",
    "fraud_overrides",
    "incidents",
    "payouts",
    "projects",
    "role_permissions",
    "transactions",
}

TELEMETRY_TABLES: Set[str] = {
    "log_gifting_events",
    "log_payment_gateway",
    "log_cloud_acl_audit",
    "log_events",
}

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|"
    r"ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|TRIGGER|EXEC|EXECUTE|MERGE)\b",
    re.IGNORECASE,
)
_TABLE_REF_RE = re.compile(r"\b(?:FROM|JOIN)\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_]*[`\"\]]?)", re.IGNORECASE)
_CTE_NAME_RE = re.compile(r"(?:WITH|,)\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", re.IGNORECASE)
_COMMENT_RE = re.compile(r"(--[^\n]*|/\*[\s\S]*?\*/)")


def validate_readonly_sql(sql: str, allowed_tables: Set[str]) -> str:
    """Validate that SQL is a single read-only SELECT/WITH query touching allowed tables only."""
    if not sql or not sql.strip():
        raise SQLSecurityError("SQL query cannot be empty.")

    stripped = _COMMENT_RE.sub(" ", sql).strip()
    if ";" in stripped.rstrip(";"):
        raise SQLSecurityError("Multiple SQL statements are not permitted.")
    cleaned = stripped.rstrip(";").strip()

    upper_start = cleaned.upper()
    if not (upper_start.startswith("SELECT") or upper_start.startswith("WITH")):
        raise SQLSecurityError("Only SELECT or WITH read-only queries are allowed.")

    forbidden_match = _FORBIDDEN_KEYWORDS.search(cleaned)
    if forbidden_match:
        raise SQLSecurityError(
            f"Forbidden SQL keyword detected: {forbidden_match.group(1).upper()}"
        )

    cte_names = {name.lower() for name in _CTE_NAME_RE.findall(cleaned)}
    referenced = {
        tbl.strip("`\"[]").lower()
        for tbl in _TABLE_REF_RE.findall(cleaned)
    }
    disallowed = {
        tbl for tbl in referenced if tbl not in allowed_tables and tbl not in cte_names
    }
    if disallowed:
        raise SQLSecurityError(
            f"Access to table(s) not permitted: {', '.join(sorted(disallowed))}"
        )

    return cleaned


class SQLSearchService:
    """Read-only SQL runner against mwi_enterprise.db and telemetry tables."""

    def __init__(
        self,
        enterprise_db_path: Optional[Path] = None,
        telemetry_db_path: Optional[Path] = None,
        max_rows: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
    ) -> None:
        settings = get_settings()
        self.enterprise_db_path = enterprise_db_path or settings.sqlite_db_path
        self.telemetry_db_path = telemetry_db_path or settings.ingestion_db_path
        self.max_rows = max_rows or settings.sql_max_rows
        self.timeout_seconds = timeout_seconds or settings.sql_timeout_seconds

    def get_enterprise_schema_summary(self) -> str:
        """Return compact human/LLM-readable schema of mwi_enterprise.db."""
        schemas = inspect_sqlite_schema(self.enterprise_db_path)
        lines = []
        for s in schemas:
            cols = ", ".join(f"{c['name']} ({c['type']})" for c in s.columns)
            fks = ", ".join(
                f"{fk['from_column']}->{fk['to_table']}.{fk['to_column']}"
                for fk in s.foreign_keys
            )
            lines.append(f"- {s.table_name} ({s.row_count} rows): {cols}" + (f" | FK: {fks}" if fks else ""))
        return "\n".join(lines)

    def execute_query(
        self,
        sql: str,
        params: Sequence[Any] = (),
        target: str = "enterprise",
    ) -> SQLQueryResult:
        """Execute a validated read-only SELECT query with timeout and row-limit caps."""
        if target == "enterprise":
            db_path = self.enterprise_db_path
            allowed = ENTERPRISE_TABLES
        elif target == "telemetry":
            db_path = self.telemetry_db_path
            allowed = TELEMETRY_TABLES
        else:
            raise SQLSecurityError(f"Unknown database target: {target}")

        validated_sql = validate_readonly_sql(sql, allowed)
        if not db_path.is_file():
            return SQLQueryResult(
                database=target,
                sql=validated_sql,
                columns=[],
                rows=[],
                row_count=0,
                error=f"Database file not found: {db_path.name}",
            )

        uri = f"file:{db_path.as_posix()}?mode=ro"
        deadline = time.monotonic() + self.timeout_seconds

        def _check_timeout() -> int:
            return 1 if time.monotonic() > deadline else 0

        try:
            conn = sqlite3.connect(uri, uri=True, timeout=self.timeout_seconds)
            conn.row_factory = sqlite3.Row
            conn.set_progress_handler(_check_timeout, 10000)
            try:
                cursor = conn.execute(validated_sql, tuple(params))
                fetched = cursor.fetchmany(self.max_rows + 1)
                columns = [desc[0] for desc in (cursor.description or [])]
            finally:
                conn.close()

            truncated = len(fetched) > self.max_rows
            rows = [dict(r) for r in fetched[: self.max_rows]]
            return SQLQueryResult(
                database=target,
                sql=validated_sql,
                columns=columns,
                rows=rows,
                row_count=len(rows),
                truncated=truncated,
            )
        except sqlite3.OperationalError as exc:
            logger.warning("SQL execution error (%s): %s", target, exc)
            return SQLQueryResult(
                database=target,
                sql=validated_sql,
                columns=[],
                rows=[],
                row_count=0,
                error=str(exc),
            )
