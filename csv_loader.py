"""CSV and Excel tabular data loader preserving row numbers and column names."""

import csv
import logging
from pathlib import Path
from typing import List

from app.ingestion.base import FileLoadResult, IngestedRecord, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)


def load_csv_file(file_path: Path) -> FileLoadResult:
    """Load a CSV file row-by-row with [LOG: <filename>:<line_number>] citations."""
    sha256 = compute_sha256(file_path)
    records: List[IngestedRecord] = []

    try:
        with file_path.open(newline="", encoding="utf-8-sig", errors="replace") as stream:
            reader = csv.DictReader(stream)
            columns = reader.fieldnames or []
            for line_number, row in enumerate(reader, start=2):
                content = " | ".join(
                    f"{col}={row.get(col, '')}" for col in columns if row.get(col, "") != ""
                )
                timestamp = row.get("timestamp_utc") or row.get("created_at")
                record = IngestedRecord(
                    source_id=f"csv:{file_path.name}:{line_number}",
                    filename=file_path.name,
                    filepath=str(file_path),
                    source_type=SourceType.CSV,
                    content=content,
                    citation=f"[LOG: {file_path.name}:{line_number}]",
                    record_id=f"{file_path.name}:{line_number}",
                    line_number=line_number,
                    timestamp_utc=timestamp,
                    metadata={"columns": columns, "row": dict(row)},
                ).ensure_entities()
                records.append(record)

        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.CSV,
            sha256=sha256,
            status="ok",
            records=records,
        )
    except Exception as exc:
        logger.warning("Failed to parse CSV %s: %s", file_path, exc)
        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.CSV,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )



def load_excel_file(file_path: Path) -> FileLoadResult:
    """Load Excel (.xlsx/.xls) sheets via pandas if available."""
    sha256 = compute_sha256(file_path)
    records: List[IngestedRecord] = []

    try:
        import pandas as pd

        sheets = pd.read_excel(file_path, sheet_name=None, dtype=str)
        for sheet_name, df in sheets.items():
            df = df.fillna("")
            columns = list(df.columns)
            for idx, row in df.iterrows():
                row_num = int(idx) + 2
                row_dict = {col: str(row[col]) for col in columns}
                content = f"sheet={sheet_name} | " + " | ".join(
                    f"{col}={val}" for col, val in row_dict.items() if val
                )
                records.append(
                    IngestedRecord(
                        source_id=f"excel:{file_path.name}:{sheet_name}:{row_num}",
                        filename=file_path.name,
                        filepath=str(file_path),
                        source_type=SourceType.EXCEL,
                        content=content,
                        citation=f"[DOC: {file_path.name}#{sheet_name}:r{row_num}]",
                        record_id=f"{sheet_name}:r{row_num}",
                        line_number=row_num,
                        metadata={"sheet": sheet_name, "columns": columns, "row": row_dict},
                    ).ensure_entities()
                )

        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.EXCEL,
            sha256=sha256,
            status="ok",
            records=records,
        )
    except Exception as exc:
        logger.warning("Failed to parse Excel %s: %s", file_path, exc)
        return FileLoadResult(
            filename=file_path.name,
            filepath=str(file_path),
            source_type=SourceType.EXCEL,
            sha256=sha256,
            status="error",
            error_message=str(exc),
        )

def load_tabular_files(folder: Path) -> List[FileLoadResult]:
    """Load all CSV and Excel files in a folder."""
    if not folder.is_dir():
        return []
    results: List[FileLoadResult] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".csv":
            results.append(load_csv_file(path))
        elif suffix in (".xlsx", ".xls"):
            results.append(load_excel_file(path))
    return results