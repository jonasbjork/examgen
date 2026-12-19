"""Generate the JSON Schema files in ``schemas/`` from the Pydantic models.

Run ``python -m examgen.schema_export`` after changing ``models.py``. A test fails
when the committed files are out of date.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Exam, QuestionBank

SCHEMA_FILES = {
    "question-bank.schema.json": (QuestionBank, "Karoshi examgen question bank"),
    "exam.schema.json": (Exam, "Karoshi examgen exam"),
}


def generate_schemas() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for filename, (model, title) in SCHEMA_FILES.items():
        schema = model.model_json_schema(mode="validation")
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            **schema,
            "title": title,
        }
        out[filename] = schema
    return out


def render(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def write_schemas(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for filename, schema in generate_schemas().items():
        (directory / filename).write_text(render(schema), encoding="utf-8")


if __name__ == "__main__":
    write_schemas(Path(__file__).resolve().parents[2] / "schemas")
