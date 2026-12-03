"""Health check and live dataset statistics endpoints."""

from collections import defaultdict
from datetime import datetime, timezone
import sqlite3
from pathlib import Path
from typing import Dict, List

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.exceptions import DatasetNotFoundError
from app.models.schemas import (
    ComponentHealth,
    DatabaseStats,
    DatasetStatsResponse,
    FormatStats,
    HealthResponse,
    TableStats,
)

router = APIRouter(tags=["health"])


def _open_readonly_sqlite(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite database strictly in read-only URI mode."""
    uri = f"file:{db_path.as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5.0)


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Report backend readiness, dataset availability, SQLite connectivity, and model config."""
    components: Dict[str, ComponentHealth] = {}

    if settings.dataset_dir.is_dir():
        components["dataset"] = ComponentHealth(
            status="ok",
            detail=f"Found dataset directory: {settings.dataset_dir.name}",
        )
    else:
        components["dataset"] = ComponentHealth(
            status="unavailable",
            detail=f"Missing dataset directory: {settings.dataset_dir}",
        )

    if settings.sqlite_db_path.is_file():
        try:
            with _open_readonly_sqlite(settings.sqlite_db_path) as conn:
                table_count = conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
                ).fetchone()[0]
            components["sqlite_db"] = ComponentHealth(
                status="ok",
                detail=f"Read-only connection ok ({table_count} tables)",
            )
        except sqlite3.Error as exc:
            components["sqlite_db"] = ComponentHealth(
                status="unavailable",
                detail=f"SQLite read error: {exc}",
            )
    else:
        components["sqlite_db"] = ComponentHealth(
            status="unavailable",
            detail=f"Missing SQLite file: {settings.sqlite_db_path.name}",
        )

    components["embeddings"] = ComponentHealth(
        status="ok",
        detail=f"Configured model: {settings.embedding_model}",
    )
    components["llm"] = ComponentHealth(
        status="ok" if settings.llm_configured else "degraded",
        detail=(
            f"Provider={settings.llm_provider}, model={settings.llm_model}"
            if settings.llm_configured
            else "No external LLM API key configured (deterministic fallback mode)"
        ),
    )

    overall_ok = (
        components["dataset"].status == "ok" and components["sqlite_db"].status == "ok"
    )
    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp_utc=datetime.now(timezone.utc),
        components=components,
    )


@router.get(
    "/dataset/stats",
    response_model=DatasetStatsResponse,
    summary="Live dataset inventory and SQLite table statistics",
)
def get_dataset_stats(
    settings: Settings = Depends(get_settings),
) -> DatasetStatsResponse:
    """Inspect the dataset folder and enterprise SQLite database in real time."""
    if not settings.dataset_dir.is_dir():
        raise DatasetNotFoundError(
            "Dataset directory not found",
            detail=str(settings.dataset_dir),
        )
    if not settings.sqlite_db_path.is_file():
        raise DatasetNotFoundError(
            "Enterprise SQLite database not found",
            detail=str(settings.sqlite_db_path),
        )

    ext_counts: Dict[str, int] = defaultdict(int)
    ext_bytes: Dict[str, int] = defaultdict(int)
    total_files = 0
    total_bytes = 0

    for file_path in sorted(settings.dataset_dir.rglob("*")):
        if not file_path.is_file() or ".git" in file_path.parts:
            continue
        size = file_path.stat().st_size
        ext = file_path.suffix.lower() or "(none)"
        ext_counts[ext] += 1
        ext_bytes[ext] += size
        total_files += 1
        total_bytes += size

    formats = [
        FormatStats(
            extension=ext,
            file_count=ext_counts[ext],
            total_bytes=ext_bytes[ext],
        )
        for ext in sorted(ext_counts.keys())
    ]

    tables: List[TableStats] = []
    total_rows = 0
    with _open_readonly_sqlite(settings.sqlite_db_path) as conn:
        table_names = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        ]
        for table_name in table_names:
            row_count = conn.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
            col_count = len(conn.execute(f'PRAGMA table_info("{table_name}")').fetchall())
            total_rows += row_count
            tables.append(
                TableStats(
                    table_name=table_name,
                    row_count=row_count,
                    column_count=col_count,
                )
            )

    database_stats = DatabaseStats(
        db_filename=settings.sqlite_db_path.name,
        size_bytes=settings.sqlite_db_path.stat().st_size,
        table_count=len(tables),
        total_rows=total_rows,
        tables=tables,
    )

    return DatasetStatsResponse(
        dataset_path=str(settings.dataset_dir),
        total_files=total_files,
        total_bytes=total_bytes,
        formats=formats,
        database=database_stats,
    )
