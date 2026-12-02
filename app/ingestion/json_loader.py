import json
from pathlib import Path

from langchain_core.documents import Document


def _flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else key
            yield from _flatten(child, child_prefix)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _flatten(child, f"{prefix}[{index}]")
    else:
        yield prefix, value


def load_json(folder):
    for path in sorted(Path(folder).glob("*.json")):
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            record = json.loads(line)
            fields = dict(_flatten(record))
            content = "\n".join(f"{key}: {value}" for key, value in fields.items())
            yield Document(
                page_content=content,
                metadata={
                    "source": str(path),
                    "fields": fields,
                    "line_number": line_number,
                    "citation": f"[LOG: {path.name}:{line_number}]",
                },
            )
