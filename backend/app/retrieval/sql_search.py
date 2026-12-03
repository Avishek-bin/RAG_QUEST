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