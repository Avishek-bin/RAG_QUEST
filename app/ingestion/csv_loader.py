import csv
from pathlib import Path

from langchain_core.documents import Document


def load_csv(folder):
    for path in sorted(Path(folder).glob("*.csv")):
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            columns = reader.fieldnames or []

            for line_number, row in enumerate(reader, 2):
                content = "\n".join(f"{column}: {row.get(column, '')}" for column in columns)
                yield Document(
                    page_content=content,
                    metadata={
                        "source": str(path),
                        "columns": columns,
                        "row": row,
                        "line_number": line_number,
                        "citation": f"[LOG: {path.name}:{line_number}]",
                    },
                )
