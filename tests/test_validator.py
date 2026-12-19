import copy
from pathlib import Path
from typing import Any

import pytest

from examgen.validator import (
    blank_placeholders,
    has_raw_html,
    parse_document,
    prose_outside_code,
    validate_file,
)


def make(q: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "bank": {"id": "b", "title": "B", "language": "sv-SE"},
        "questions": [copy.deepcopy(q)],
    }


def messages(q: dict[str, Any]) -> list[str]:
    doc, issues = parse_document(make(q), "f.yaml")
    assert (doc is None) == bool(issues)
    return [f"{i.location}|{i.message}" for i in issues]


def opts(*ids: str) -> list[dict[str, str]]:
    return [{"id": i, "text": i.upper()} for i in ids]


def sc(**kw: Any) -> dict[str, Any]:
    return {
        "id": "Q-1",
        "type": "single_choice",
        "points": 1,
        "question": "Q?",
        "options": opts("a", "b"),
        "correct": "a",
        **kw,
    }


def test_valid_question_has_no_issues() -> None:
    assert messages(sc()) == []


def test_single_choice_correct_must_exist() -> None:
    assert any(
        "correct|refers to an option id that does not exist" in m for m in messages(sc(correct="z"))
    )


def test_error_messages_do_not_leak_answer_values() -> None:
    out = " ".join(messages(sc(correct="secretanswer")))
    assert "secretanswer" not in out


def test_duplicate_option_ids() -> None:
    assert any("duplicate option id 'a'" in m for m in messages(sc(options=opts("a", "a"))))


def mc(**kw: Any) -> dict[str, Any]:
    return {
        "id": "Q-2",
        "type": "multiple_choice",
        "points": 2,
        "question": "Q?",
        "options": opts("a", "b", "c"),
        "correct": ["a", "b"],
        **kw,
    }


def test_multiple_choice_valid() -> None:
    assert messages(mc()) == []


def test_multiple_choice_all_options_correct_rejected() -> None:
    assert any(
        "at least one option must be incorrect" in m for m in messages(mc(correct=["a", "b", "c"]))
    )


def test_multiple_choice_unknown_and_duplicate_correct() -> None:
    out = messages(mc(correct=["a", "a", "z"]))
    assert any("listed more than once" in m for m in out)
    assert any("does not exist" in m for m in out)


def essay(points: int, *crit: int) -> dict[str, Any]:
    return {
        "id": "Q-3",
        "type": "essay",
        "points": points,
        "question": "Förklara.",
        "assessment": {
            "method": "manual",
            "criteria": [{"description": f"k{i}", "points": p} for i, p in enumerate(crit)],
        },
    }


def test_essay_criteria_must_sum_to_points() -> None:
    assert messages(essay(4, 2, 2)) == []
    assert any("sum to 3, question has 4" in m for m in messages(essay(4, 1, 2)))


def test_essay_rejects_manual_method_other_than_manual_and_correct_field() -> None:
    q = essay(2, 2)
    q["correct"] = "x"
    assert messages(q)  # extra field rejected


def fb(question: str, blanks: list[str]) -> dict[str, Any]:
    return {
        "id": "Q-4",
        "type": "fill_blank",
        "points": 2,
        "question": question,
        "blanks": {b: {"correct": ["x"]} for b in blanks},
    }


def test_fill_blank_valid() -> None:
    assert messages(fb("A {{one}} och {{two}}.", ["one", "two"])) == []


def test_fill_blank_missing_unused_and_duplicate() -> None:
    assert any("{{b}} has no entry" in m for m in messages(fb("A {{a}} {{b}}", ["a"])))
    assert any("'c' is defined but not used" in m for m in messages(fb("A {{a}}", ["a", "c"])))
    assert any("{{a}} appears more than once" in m for m in messages(fb("{{a}} {{a}}", ["a"])))


def test_fill_blank_invalid_name() -> None:
    assert any("invalid blank name" in m for m in messages(fb("A {{1x}}", ["a"])))


def test_fill_blank_ignores_code() -> None:
    q = fb("Port {{p}}.\n\n```text\n{{ignored}}\n```\nOch `{{ocksa}}`.", ["p"])
    assert messages(q) == []


def test_matching_duplicates() -> None:
    q = {
        "id": "Q-5",
        "type": "matching",
        "points": 2,
        "question": "M",
        "pairs": [{"left": "a", "right": "x"}, {"left": "a", "right": "x"}],
    }
    out = messages(q)
    assert any("left value 'a'" in m for m in out)
    assert any("right value 'x'" in m for m in out)


def test_ordering_duplicates() -> None:
    q = {"id": "Q-6", "type": "ordering", "points": 2, "question": "O", "items": ["a", "a"]}
    assert any("listed more than once" in m for m in messages(q))


def test_raw_html_rejected_but_code_allowed() -> None:
    assert any("raw HTML" in m for m in messages(sc(question="Hej <b>fet</b>")))
    assert messages(sc(question="Använd `<div>` i HTML.\n\n```html\n<p>x</p>\n```")) == []
    assert messages(sc(question="a < b och c > d")) == []
    assert messages(sc(question="Se <https://example.com>")) == []


def test_helpers() -> None:
    assert prose_outside_code("a `x` b\n```\ncode\n```\nc").split() == ["a", "b", "c"]
    assert has_raw_html("<script>x</script>")
    assert blank_placeholders("{{a}} `{{b}}` {{c}}") == ["a", "c"]


def test_duplicate_question_ids_in_a_bank() -> None:
    data = make(sc())
    data["questions"].append(copy.deepcopy(data["questions"][0]))
    _, issues = parse_document(data, "f.yaml")
    assert any("duplicate question id 'Q-1'" in i.message for i in issues)


def test_structure_error_names_question_and_field() -> None:
    _, issues = parse_document(make(sc(points=0)), "f.yaml")
    assert [str(i) for i in issues] == [
        "f.yaml: questions[0] (Q-1).points: Input should be greater than 0"
    ]


def test_bank_and_exam_together_rejected() -> None:
    data = make(sc())
    data["exam"] = {"id": "e", "title": "E", "language": "sv"}
    _, issues = parse_document(data, "f.yaml")
    assert "not both" in issues[0].message


def test_neither_bank_nor_exam() -> None:
    _, issues = parse_document({"schema_version": 1}, "f.yaml")
    assert "missing 'bank' or 'exam'" in issues[0].message


def test_non_mapping_document() -> None:
    _, issues = parse_document(["a"], "f.yaml")
    assert "YAML mapping" in issues[0].message


def exam_with(grading: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "exam": {"id": "e", "title": "E", "language": "sv-SE"},
        "grading": {"type": "percentage", "thresholds": grading},
        "questions": [sc()],
    }


@pytest.mark.parametrize(
    ("thresholds", "ok"),
    [
        ({"IG": 0, "G": 60, "VG": 85}, True),
        ({"F": 0, "E": 50, "A": 90}, True),
        ({"IG": 0, "G": 60, "VG": 60}, False),
        ({"IG": 10, "G": 60}, False),
        ({"IG": 0, "G": 85, "VG": 60}, False),
        ({"IG": 0, "G": 101}, False),
        ({"IG": 0, "G": 60.5}, False),
    ],
)
def test_grading_thresholds(thresholds: dict[str, Any], ok: bool) -> None:
    doc, _ = parse_document(exam_with(thresholds), "e.yaml")
    assert (doc is not None) is ok


# --- Files and banks ---------------------------------------------------------------------------


def test_fixture_bank_and_exams_validate(fixtures: Path) -> None:
    for rel in ("banks/all-types.yaml", "exams/standalone.yaml", "exams/from-banks.yaml"):
        result = validate_file(fixtures / rel)
        assert result.ok, [str(i) for i in result.issues]


def test_exam_from_banks_resolves_banks(fixtures: Path) -> None:
    result = validate_file(fixtures / "exams" / "from-banks.yaml")
    assert [b.path.name for b in result.banks] == ["all-types.yaml", "small.yaml"]


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


BANK_A = """schema_version: 1
bank: {id: a, title: A, language: sv-SE}
questions:
  - {id: D-1, type: true_false, points: 1, category: c, question: "Q?", correct: true}
"""


def exam_text(banks: str, selection: str) -> str:
    return f"""schema_version: 1
exam: {{id: e, title: E, language: sv-SE}}
banks:
{banks}
selection:
{selection}
"""


def test_duplicate_ids_across_banks(tmp_path: Path) -> None:
    write(tmp_path / "banks/a.yaml", BANK_A)
    write(tmp_path / "banks/b.yaml", BANK_A.replace("id: a,", "id: b,"))
    exam = write(
        tmp_path / "exams/e.yaml",
        exam_text("  - ../banks/a.yaml\n  - ../banks/b.yaml", "  - {category: c, count: 1}"),
    )
    result = validate_file(exam, root=tmp_path)
    assert any("question id 'D-1' exists in both" in i.message for i in result.issues)


def test_bank_path_outside_root_rejected(tmp_path: Path) -> None:
    write(tmp_path / "outside/a.yaml", BANK_A)
    exam = write(
        tmp_path / "project/exams/e.yaml",
        exam_text("  - ../../outside/a.yaml", "  - {category: c, count: 1}"),
    )
    result = validate_file(exam, root=tmp_path / "project")
    assert any("outside the project root" in i.message for i in result.issues)


def test_missing_bank_file(tmp_path: Path) -> None:
    exam = write(tmp_path / "e.yaml", exam_text("  - nope.yaml", "  - {category: c, count: 1}"))
    result = validate_file(exam, root=tmp_path)
    assert any("file not found" in i.message for i in result.issues)


def test_referenced_bank_that_is_invalid_reports_its_errors(tmp_path: Path) -> None:
    write(tmp_path / "banks/a.yaml", BANK_A.replace("points: 1", "points: 0"))
    exam = write(
        tmp_path / "exams/e.yaml", exam_text("  - ../banks/a.yaml", "  - {category: c, count: 1}")
    )
    result = validate_file(exam, root=tmp_path)
    assert not result.ok
    assert any("points" in i.location for i in result.issues)


def test_exam_referencing_an_exam_is_rejected(tmp_path: Path) -> None:
    other = write(
        tmp_path / "x.yaml",
        "schema_version: 1\nexam: {id: x, title: X, language: sv}\nquestions:\n"
        "  - {id: D-1, type: true_false, points: 1, question: Q, correct: true}\n",
    )
    exam = write(tmp_path / "e.yaml", exam_text(f"  - {other.name}", "  - {category: c, count: 1}"))
    result = validate_file(exam, root=tmp_path)
    assert any("is an exam, not a question bank" in i.message for i in result.issues)


def test_insufficient_selection_reports_rule(tmp_path: Path) -> None:
    write(tmp_path / "banks/a.yaml", BANK_A)
    exam = write(
        tmp_path / "exams/e.yaml", exam_text("  - ../banks/a.yaml", "  - {category: c, count: 2}")
    )
    result = validate_file(exam, root=tmp_path)
    assert [str(i) for i in result.issues] == [
        f"{exam}: selection[0]: asks for 2 questions, only 1 match"
    ]


def test_overlapping_rules_cannot_reuse_questions(tmp_path: Path) -> None:
    write(tmp_path / "banks/a.yaml", BANK_A)
    exam = write(
        tmp_path / "exams/e.yaml",
        exam_text(
            "  - ../banks/a.yaml", "  - {category: c, count: 1}\n  - {type: true_false, count: 1}"
        ),
    )
    result = validate_file(exam, root=tmp_path)
    assert any("rules ask for 2 unique questions, only 1 match" in i.message for i in result.issues)


def test_missing_and_non_utf8_files(tmp_path: Path) -> None:
    assert "file not found" in validate_file(tmp_path / "x.yaml").issues[0].message
    bad = tmp_path / "bad.yaml"
    bad.write_bytes("a: å".encode("latin-1"))
    assert "UTF-8" in validate_file(bad).issues[0].message
