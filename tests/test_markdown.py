from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from examgen.cli import app
from examgen.exporters import ExportError
from examgen.exporters.markdown import (
    render_student,
    render_teacher,
    replace_blanks,
    student_report,
)
from examgen.generator import ExamVariant, generate_variant
from examgen.validator import validate_file

ROOT = Path(__file__).resolve().parents[1]
COMPAT = ROOT / "compat" / "itslearning" / "exam.yaml"
runner = CliRunner()

# Strings that exist only in answer-related fields of the compat bank.
SECRETS = [
    "Förklarar hur kärnan används",  # essay criterion
    "Beskriver skillnader i isolering",
    "En virtuell maskin kör egen kärna",  # model answer
    "Security-Enhanced Linux",  # accepted short answer variant
    "SELinux",
    "mkdir`",  # accepted answer in code form
    "Poängregel",
    "Rätt svar",
    "Godkända svar",
    "KOMPAT-0",  # question IDs
    "category",
    "tags",
    "kompat-itslearning ",
    "seed",
]


def compat_variant() -> ExamVariant:
    result = validate_file(COMPAT)
    assert result.ok
    return generate_variant(result)


def custom_variant(tmp_path: Path, language: str = "sv-SE", **extra: Any) -> ExamVariant:
    doc = {
        "schema_version": 1,
        "exam": {"id": "e", "title": "Provet", "language": language, "description": "Läs noga."},
        "settings": {"duration": 45},
        "questions": [
            {
                "id": "H-1", "type": "single_choice", "points": 2, "category": "hemlig-kategori",
                "tags": ["hemlig-tagg"], "question": "Vilken?",
                "options": [{"id": "a", "text": "Alfa"}, {"id": "b", "text": "Beta"}],
                "correct": "b", "explanation": "HEMLIG-FÖRKLARING",
            },
            {
                "id": "H-2", "type": "essay", "points": 2, "question": "Resonera.",
                "assessment": {
                    "method": "manual",
                    "criteria": [{"description": "HEMLIGT-KRITERIUM", "points": 2}],
                    "model_answer": "HEMLIGT-MODELLSVAR",
                },
            },
        ],
        **extra,
    }  # fmt: skip
    path = tmp_path / "exam.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    result = validate_file(path, root=tmp_path)
    assert result.ok, [str(i) for i in result.issues]
    return generate_variant(result, seed=1)


# --- Student version ---------------------------------------------------------------------------


def test_student_version_leaks_nothing() -> None:
    text = render_student(compat_variant())
    for secret in SECRETS:
        assert secret not in text, secret
    assert "[x]" not in text.lower()


def test_student_version_leaks_no_private_fields(tmp_path: Path) -> None:
    text = render_student(custom_variant(tmp_path))
    for secret in ("HEMLIG", "hemlig", "H-1", "H-2", "Rätt svar"):
        assert secret not in text, secret
    assert "Läs noga." in text and "Provet" in text


def test_student_header_numbering_and_facts(tmp_path: Path) -> None:
    text = render_student(custom_variant(tmp_path))
    assert text.startswith("# Provet\n")
    assert "Provtid: 45 minuter" in text and "Totalt: 4 poäng" in text
    assert "## Fråga 1 (2 poäng)" in text and "## Fråga 2 (2 poäng)" in text


def test_student_keeps_code_blocks_and_swedish_characters() -> None:
    text = render_student(compat_variant())
    assert 'for i in {1..5}; do\n    echo "$i"\ndone' in text
    assert "```bash" in text
    assert "Räksmörgås med smör, ål och öl" in text
    assert "a < b && c > d" in text


def test_student_options_follow_the_manifest_order() -> None:
    variant = compat_variant()
    sel = next(i for i in variant.items if i.question.id == "KOMPAT-001")
    texts = {o.id: o.text for o in sel.question.options}  # type: ignore[union-attr]
    expected = [f"- **{'ABCD'[i]}.** {texts[o]}" for i, o in enumerate(sel.order or ())]
    text = render_student(variant)
    assert "\n".join(expected) in text


def test_student_blanks_become_lines_but_code_is_untouched() -> None:
    text = render_student(compat_variant())
    assert "{{port}}" not in text and "{{ssh_port}}" not in text
    assert "`{{exempel}}`" in text
    assert text.count(r"\_\_\_\_\_\_\_\_\_\_") >= 2


def test_matching_columns_are_not_aligned_with_the_answer() -> None:
    variant = compat_variant()
    sel = next(i for i in variant.items if i.question.id == "KOMPAT-010")
    text = render_student(variant)
    section = text[text.index("## Fråga 10") : text.index("## Fråga 11")]
    shown = [line.split("** ", 1)[1] for line in section.splitlines() if line.startswith("- **")]
    assert shown == list(sel.order or ())
    assert shown != [p.right for p in sel.question.pairs]  # type: ignore[union-attr]


def test_replace_blanks_skips_fences_and_inline_code() -> None:
    src = "A {{a}} och `{{b}}` och ``{{c}}``.\n```\n{{d}}\n```\n~~~~\n{{e}}\n~~~~\nB {{f}}"
    out = replace_blanks(src, "___")
    assert out == "A ___ och `{{b}}` och ``{{c}}``.\n```\n{{d}}\n```\n~~~~\n{{e}}\n~~~~\nB ___"


def test_unsupported_language_aborts(tmp_path: Path) -> None:
    variant = custom_variant(tmp_path, language="fi-FI")
    with pytest.raises(ExportError, match="fi-FI"):
        render_student(variant)
    with pytest.raises(ExportError, match="fi-FI"):
        render_teacher(variant)


def test_english_labels(tmp_path: Path) -> None:
    text = render_student(custom_variant(tmp_path, language="en-GB"))
    assert "Question 1 (2 points)" in text and "Time: 45 minutes" in text
    assert "Choose one option." in text


def test_student_report_has_no_answers() -> None:
    text = student_report(compat_variant()).render()
    assert "no answers" in text
    for secret in ("SELinux", "mkdir"):
        assert secret not in text


# --- Teacher key -------------------------------------------------------------------------------


def test_teacher_key_has_answers_ids_and_rules() -> None:
    text = render_teacher(compat_variant())
    for needle in (
        "KOMPAT-001",
        "**Rätt svar:**\n\n- **C.** 5 (`b`)",  # letter in the presented order, id for the record
        "Godkända svar:** `SELinux`, `Security-Enhanced Linux` (skiftläge ignoreras)",
        "Förklarar hur kärnan används",
        "En virtuell maskin kör egen kärna",
        "Lucka `port`: `53`",
        "1 pwd → **C.** Visa aktuell katalog",
        "Allt eller inget.",
        "G: från 60% (18 poäng)",
        "VG: från 85% (25.5 poäng)",
        "Variant: `kompat-itslearning-",
    ):
        assert needle in text, needle


def test_teacher_key_letters_match_the_student_version() -> None:
    variant = compat_variant()
    student, teacher = render_student(variant), render_teacher(variant)
    sel = next(i for i in variant.items if i.question.id == "KOMPAT-003")
    for oid in sel.question.correct:  # type: ignore[union-attr]
        text = {o.id: o.text for o in sel.question.options}[oid]  # type: ignore[union-attr]
        letter = "ABCDE"[list(sel.order or ()).index(oid)]
        assert f"- **{letter}.** {text}" in student
        assert f"- **{letter}.** {text} (`{oid}`)" in teacher


def test_teacher_key_shows_explanations_and_partial_rule(tmp_path: Path) -> None:
    doc = {
        "schema_version": 1,
        "exam": {"id": "e", "title": "E", "language": "sv-SE"},
        "questions": [
            {
                "id": "P-1", "type": "multiple_choice", "points": 3, "question": "Q?",
                "scoring": "partial", "correct": ["a", "b"], "explanation": "Därför.\n\nOch så.",
                "options": [{"id": c, "text": c} for c in "abc"],
            }
        ],
    }  # fmt: skip
    path = tmp_path / "e.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    text = render_teacher(generate_variant(validate_file(path, root=tmp_path), seed=3))
    assert "Delpoäng: poäng × max(0, (valda rätta − valda felaktiga) / antal rätta)." in text
    assert "> Därför.\n>\n> Och så." in text


# --- CLI ---------------------------------------------------------------------------------------


def generate(out: Path) -> None:
    r = runner.invoke(app, ["generate", str(COMPAT), "-o", str(out), "--root", str(ROOT)])
    assert r.exit_code == 0, r.output


def test_cli_export_markdown_and_key(tmp_path: Path) -> None:
    generate(tmp_path)
    args = ["-o", str(tmp_path), "--root", str(ROOT)]
    r1 = runner.invoke(app, ["export", str(COMPAT), "-f", "markdown", *args])
    r2 = runner.invoke(app, ["key", str(COMPAT), *args])
    assert r1.exit_code == 0, r1.output
    assert r2.exit_code == 0, r2.output
    student = next(tmp_path.glob("*.student.md")).read_text(encoding="utf-8")
    key = next(tmp_path.glob("*.key.md")).read_text(encoding="utf-8")
    assert "Förklarar hur kärnan" not in student and "Förklarar hur kärnan" in key
    assert next(tmp_path.glob("*.markdown.report.txt"))
    assert "do not share" in r2.output


def test_cli_outputs_are_reproducible_after_deleting_output(tmp_path: Path) -> None:
    out = tmp_path / "output"
    args = ["-o", str(out), "--root", str(ROOT)]

    def build() -> dict[str, bytes]:
        generate(out)
        runner.invoke(app, ["export", str(COMPAT), "-f", "markdown", *args])
        runner.invoke(app, ["export", str(COMPAT), "-f", "qti21", *args])
        runner.invoke(app, ["key", str(COMPAT), *args])
        return {p.name: p.read_bytes() for p in sorted(out.iterdir())}

    first = build()
    import shutil

    shutil.rmtree(out)
    assert build() == first
    assert len(first) == 6  # manifest, student, key, zip, two reports


def test_cli_key_without_manifest_fails(tmp_path: Path) -> None:
    r = runner.invoke(app, ["key", str(COMPAT), "-o", str(tmp_path), "--root", str(ROOT)])
    assert r.exit_code == 1
    assert "run 'examgen generate' first" in r.output
    assert not list(tmp_path.iterdir())


def test_cli_key_rejects_a_bank() -> None:
    r = runner.invoke(app, ["key", str(COMPAT.parent / "bank.yaml")])
    assert r.exit_code == 1
    assert "needs an exam" in r.output


def test_cli_key_help() -> None:
    assert runner.invoke(app, ["key", "--help"]).exit_code == 0
