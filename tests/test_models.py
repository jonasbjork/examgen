import copy
import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from pydantic import ValidationError

from examgen.loader import load_yaml_file
from examgen.models import Exam, QuestionBank
from examgen.schema_export import generate_schemas, render

ROOT = Path(__file__).resolve().parents[1]
SC1 = {
    "id": "Q-1",
    "type": "single_choice",
    "points": 1,
    "question": "Fråga?",
    "options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}],
    "correct": "a",
}


def bank(*questions: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "bank": {"id": "b", "title": "B", "language": "sv-SE"},
        "questions": [copy.deepcopy(q) for q in (questions or (SC1,))],
    }


def test_all_eight_types_load(fixtures: Path) -> None:
    doc = QuestionBank.model_validate(load_yaml_file(fixtures / "banks" / "all-types.yaml"))
    assert {q.type for q in doc.questions} == {
        "single_choice",
        "multiple_choice",
        "true_false",
        "short_answer",
        "essay",
        "fill_blank",
        "matching",
        "ordering",
    }


def test_defaults_per_type(fixtures: Path) -> None:
    doc = QuestionBank.model_validate(load_yaml_file(fixtures / "banks" / "all-types.yaml"))
    by_id = {q.id: q for q in doc.questions}
    assert by_id["T-006"].scoring == "partial"
    assert by_id["T-007"].scoring == "partial"
    assert by_id["T-008"].scoring == "all_or_nothing"
    assert by_id["T-004"].case_sensitive is True


def test_unknown_field_rejected() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        QuestionBank.model_validate(bank({**SC1, "colour": "red"}))


def test_type_specific_field_on_wrong_type_rejected() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        QuestionBank.model_validate(bank({**SC1, "blanks": {}}))


def test_unknown_type_rejected() -> None:
    with pytest.raises(ValidationError):
        QuestionBank.model_validate(bank({**SC1, "type": "scenario"}))


@pytest.mark.parametrize("points", [0, -1, 1.5, "2", True])
def test_points_must_be_positive_integer(points: Any) -> None:
    with pytest.raises(ValidationError):
        QuestionBank.model_validate(bank({**SC1, "points": points}))


def test_true_false_requires_real_boolean() -> None:
    tf = {"id": "Q-2", "type": "true_false", "points": 1, "question": "X?", "correct": "true"}
    with pytest.raises(ValidationError):
        QuestionBank.model_validate(bank(tf))


def test_unquoted_number_is_not_a_string() -> None:
    sa = {"id": "Q-3", "type": "short_answer", "points": 1, "question": "Port?", "correct": [53]}
    with pytest.raises(ValidationError):
        QuestionBank.model_validate(bank(sa))


@pytest.mark.parametrize("bad_id", ["1abc", "a b", "", "å-1", "-x"])
def test_id_pattern(bad_id: str) -> None:
    with pytest.raises(ValidationError):
        QuestionBank.model_validate(bank({**SC1, "id": bad_id}))


def test_schema_version_must_be_1() -> None:
    data = bank()
    data["schema_version"] = 2
    with pytest.raises(ValidationError):
        QuestionBank.model_validate(data)


def test_empty_question_list_rejected() -> None:
    data = bank()
    data["questions"] = []
    with pytest.raises(ValidationError):
        QuestionBank.model_validate(data)


def exam(**extra: Any) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "exam": {"id": "e", "title": "E", "language": "sv-SE"},
        **extra,
    }


def test_exam_forms_cannot_be_mixed() -> None:
    with pytest.raises(ValidationError, match="not both"):
        Exam.model_validate(
            exam(questions=[SC1], banks=["a.yaml"], selection=[{"count": 1, "category": "x"}])
        )


def test_exam_needs_a_form() -> None:
    with pytest.raises(ValidationError, match="needs either"):
        Exam.model_validate(exam())


def test_banks_and_selection_go_together() -> None:
    with pytest.raises(ValidationError, match="together"):
        Exam.model_validate(exam(banks=["a.yaml"]))


def test_selection_rule_needs_filter() -> None:
    with pytest.raises(ValidationError, match="at least one filter"):
        Exam.model_validate(exam(banks=["a.yaml"], selection=[{"count": 3}]))


def test_selection_count_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Exam.model_validate(exam(banks=["a.yaml"], selection=[{"count": 0, "category": "x"}]))


def test_committed_json_schemas_are_current() -> None:
    for filename, schema in generate_schemas().items():
        committed = (ROOT / "schemas" / filename).read_text(encoding="utf-8")
        assert committed == render(schema), f"run: python -m examgen.schema_export ({filename})"


def test_json_schema_accepts_fixtures_and_rejects_bad_data(fixtures: Path) -> None:
    schemas = {n: json.loads((ROOT / "schemas" / n).read_text("utf-8")) for n in generate_schemas()}
    bank_schema = schemas["question-bank.schema.json"]
    jsonschema.validate(load_yaml_file(fixtures / "banks" / "all-types.yaml"), bank_schema)
    jsonschema.validate(
        load_yaml_file(fixtures / "exams" / "from-banks.yaml"), schemas["exam.schema.json"]
    )
    jsonschema.validate(
        load_yaml_file(fixtures / "exams" / "standalone.yaml"), schemas["exam.schema.json"]
    )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bank({**SC1, "points": 0}), bank_schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bank({**SC1, "colour": "red"}), bank_schema)
