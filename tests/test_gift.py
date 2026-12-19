"""GIFT export tests.

``parse_gift`` below is a port of the relevant parts of Moodle's GIFT importer
(question/format/gift/format.php, main branch, read 2026-12-19). It checks that our
output is read the way we intend. It is a model of Moodle, not a real import: the
manual test in doc/compatibility.md is still required.
"""

import itertools
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from examgen.cli import app
from examgen.exporters import ExportError
from examgen.exporters.gift import _WEIGHTS, escape, gift_report, render_gift
from examgen.generator import ExamVariant, generate_variant
from examgen.scoring import score_question
from examgen.validator import validate_file

ROOT = Path(__file__).resolve().parents[1]
MOODLE = ROOT / "compat" / "moodle" / "exam.yaml"
ITSLEARNING = ROOT / "compat" / "itslearning" / "exam.yaml"
runner = CliRunner()

# --- Port of Moodle's parser -------------------------------------------------------------------

_ESC = ["\\:", "\\#", "\\=", "\\{", "\\}", "\\~", "\\n"]
_PLACEHOLDER = ["&&058;", "&&035;", "&&061;", "&&123;", "&&125;", "&&126;", "&&010"]
_CHARS = [":", "#", "=", "{", "}", "~", "\n"]
_WEIGHT = re.compile(r"^%\-*([0-9]{1,2})\.?([0-9]*)%")


def moodle_pre(s: str) -> str:
    s = s.replace("\\\\", "&&092;")
    for e, p in zip(_ESC, _PLACEHOLDER, strict=True):
        s = s.replace(e, p)
    return s.replace("&&092;", "\\")


def moodle_post(s: str) -> str:
    for p, c in zip(_PLACEHOLDER, _CHARS, strict=True):
        s = s.replace(p, c)
    return s


def parse_text(s: str) -> tuple[str, str | None]:
    fmt = None
    if s.startswith("["):
        name = s[1 : s.index("]")]
        if name in ("html", "plain", "moodle", "markdown"):
            fmt, s = name, s[s.index("]") + 1 :]
    return moodle_post(s).strip(), fmt


def parse_question(chunk: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in chunk.split("\n") if not ln.strip().startswith("//")]
    text = moodle_pre("\n".join(lines).strip())
    assert text.startswith("::")
    text = text[2:]
    name_end = text.index("::")
    name, text = moodle_post(text[:name_end]), text[name_end + 2 :].strip()
    start, finish = text.index("{"), text.index("}")
    answertext = text[start + 1 : finish].strip()
    if text.endswith("}"):
        qtext = text[:start] + text[finish + 1 :]
    else:
        qtext = text[:start] + "_____" + text[finish + 1 :]
    qtext, fmt = parse_text(qtext)
    out: dict[str, Any] = {"name": name, "text": qtext, "format": fmt}

    if answertext == "":
        out["qtype"] = "essay"
    elif answertext[0] == "#":
        out["qtype"] = "numerical"
    elif "~" in answertext:
        out["qtype"] = "multichoice"
        out["single"] = "=" in answertext  # Moodle: single answer when any answer has '='
        answers = answertext.replace("=", "~=").split("~")
        if not answers[0].strip():
            answers.pop(0)
        parsed = []
        for a in answers:
            a = a.strip()
            if a.startswith("="):
                weight, a = 1.0, a[1:]
            elif _WEIGHT.match(a):
                end = a.index("%", 1)
                weight, a = float(a[1:end]) / 100, a[end + 1 :]
            else:
                weight = 0.0
            parsed.append((parse_text(a.split("#", 1)[0].strip())[0], weight))
        out["answers"] = parsed
    elif "=" in answertext and "->" in answertext:
        out["qtype"] = "match"
        pairs = []
        for a in answertext.split("="):
            if not a.strip():
                continue
            left, right = a.split("->", 1)
            pairs.append((parse_text(left)[0], moodle_post(right).strip()))
        out["pairs"] = pairs
    else:
        check = answertext.split("#")[0].strip() if answertext.find("#") > 0 else answertext
        if check in ("T", "TRUE", "F", "FALSE"):
            out["qtype"] = "truefalse"
            out["correct"] = check in ("T", "TRUE")
        else:
            out["qtype"] = "shortanswer"
            out["answers"] = [
                parse_text(a.strip().split("#", 1)[0])[0]
                for a in answertext.split("=")
                if a.strip()
            ]
    return out


def parse_gift(text: str) -> list[dict[str, Any]]:
    chunks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    questions = []
    for chunk in chunks:
        if all(ln.strip().startswith("//") or not ln.strip() for ln in chunk.split("\n")):
            continue
        questions.append(parse_question(chunk))
    return questions


# --- Helpers -----------------------------------------------------------------------------------


def moodle_variant() -> ExamVariant:
    result = validate_file(MOODLE)
    assert result.ok, [str(i) for i in result.issues]
    return generate_variant(result)


def custom_variant(tmp_path: Path, *questions: dict[str, Any]) -> ExamVariant:
    doc = {
        "schema_version": 1,
        "exam": {"id": "e", "title": "E", "language": "sv-SE"},
        "questions": [{"points": 2, "question": "Q?", **q} for q in questions],
    }
    path = tmp_path / "e.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    result = validate_file(path, root=tmp_path)
    assert result.ok, [str(i) for i in result.issues]
    return generate_variant(result, seed=1)


def by_name(variant: ExamVariant) -> dict[str, dict[str, Any]]:
    return {q["name"]: q for q in parse_gift(render_gift(variant))}


def sc(qid: str = "A-1", **kw: Any) -> dict[str, Any]:
    return {
        "id": qid, "type": "single_choice",
        "options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}], "correct": "a", **kw,
    }  # fmt: skip


# --- Parsing as Moodle would ---------------------------------------------------------------------


def test_every_question_is_read_as_the_intended_moodle_type() -> None:
    parsed = by_name(moodle_variant())
    assert {k: v["qtype"] for k, v in parsed.items()} == {
        "MOODLE-001": "multichoice",
        "MOODLE-002": "multichoice",
        "MOODLE-003": "multichoice",
        "MOODLE-004": "truefalse",
        "MOODLE-005": "truefalse",
        "MOODLE-006": "shortanswer",
        "MOODLE-007": "essay",
        "MOODLE-008": "shortanswer",
        "MOODLE-009": "match",
    }
    assert all(v["format"] == "markdown" for v in parsed.values())
    assert len(parsed) == 9


def test_text_survives_escaping_exactly() -> None:
    parsed = by_name(moodle_variant())
    assert parsed["MOODLE-001"]["text"] == (
        'Studera följande Bash-skript:\n\n```bash\nfor i in {1..5}; do\n    echo "$i"\n'
        "done\n```\n\nHur många gånger körs kommandot `echo`?"
    )
    assert parsed["MOODLE-002"]["text"] == (
        "Vilket alternativ innehåller GIFT-specialtecken: kolon, rubrik # och {klammer}?"
    )
    options = dict(parsed["MOODLE-002"]["answers"])
    assert "{klammer} och # och : och \\ i klartext" in options
    assert "a = b ~ c" in options
    assert 'Tom & Jerry säger "hej"' in options
    assert "Räksmörgås med smör, ål och öl" in options


def test_single_choice_has_exactly_one_full_credit_answer() -> None:
    q = by_name(moodle_variant())["MOODLE-001"]
    assert q["single"] is True
    assert sorted((t, w) for t, w in q["answers"]) == [
        ("4", 0.0), ("5", 1.0), ("6", 0.0), ("Oändligt antal gånger", 0.0)
    ]  # fmt: skip


def test_multiple_answers_use_percentage_weights_and_no_equals_sign() -> None:
    q = by_name(moodle_variant())["MOODLE-003"]
    assert q["single"] is False
    weights = dict(q["answers"])
    assert weights == pytest.approx(
        {"ps": 1 / 3, "top": 1 / 3, "htop": 1 / 3, "chmod": -1 / 3, "mkdir": -1 / 3}, abs=1e-6
    )


def test_true_false_and_short_answer_and_missing_word() -> None:
    parsed = by_name(moodle_variant())
    assert parsed["MOODLE-004"]["correct"] is True
    assert parsed["MOODLE-005"]["correct"] is False
    assert parsed["MOODLE-006"]["answers"] == ["SELinux", "Security-Enhanced Linux"]
    gap = parsed["MOODLE-008"]
    assert gap["answers"] == ["53"]
    assert gap["text"] == "DNS använder normalt port _____ för namnuppslagning."


def test_missing_word_in_the_middle_keeps_a_gap_marker(tmp_path: Path) -> None:
    v = custom_variant(
        tmp_path,
        {
            "id": "F-1", "type": "fill_blank", "question": "Port {{p}} används av DNS.\n\n"
            "Kod: `{{x}}`", "blanks": {"p": {"correct": ["53"], "case_sensitive": False}},
        },
    )  # fmt: skip
    q = by_name(v)["F-1"]
    assert q["qtype"] == "shortanswer" and q["answers"] == ["53"]
    assert q["text"] == "Port _____ används av DNS.\n\nKod: `{{x}}`"


def test_matching_pairs_and_essay() -> None:
    parsed = by_name(moodle_variant())
    assert parsed["MOODLE-009"]["pairs"] == [
        ("pwd", "Visa aktuell katalog"),
        ("mkdir", "Skapa katalog"),
        ("chmod", "Ändra filbehörigheter"),
        ("chown", "Ändra filens ägare"),
    ]
    assert parsed["MOODLE-007"]["text"].startswith("Förklara skillnaden")
    assert "\n\n" in parsed["MOODLE-007"]["text"]


def test_answer_order_follows_the_manifest() -> None:
    variant = moodle_variant()
    sel = next(i for i in variant.items if i.question.id == "MOODLE-001")
    texts = {o.id: o.text for o in sel.question.options}  # type: ignore[union-attr]
    got = [t for t, _ in by_name(variant)["MOODLE-001"]["answers"]]
    assert got == [texts[o] for o in sel.order or ()]


def test_no_blank_lines_inside_a_question() -> None:
    text = render_gift(moodle_variant())
    for chunk in re.split(r"\n\s*\n", text):
        assert chunk.count("::") in (0, 2)  # one question per chunk (or the header)


# --- Scoring equivalence -----------------------------------------------------------------------


@pytest.mark.parametrize("n", sorted(_WEIGHTS))
def test_multichoice_weights_reproduce_the_partial_formula(n: int) -> None:
    weight = float(_WEIGHTS[n]) / 100
    for right, wrong in itertools.product(range(n + 1), range(4)):
        moodle = min(max(0.0, right * weight - wrong * weight), 1.0)
        ours = max(0, right - wrong) / n
        assert moodle == pytest.approx(ours, abs=1e-6), (n, right, wrong)
    # Moodle treats > 0.999999 as fully correct
    assert n * weight > 0.999999


def test_moodle_grade_equals_examgen_score_for_every_subset() -> None:
    variant = moodle_variant()
    sel = next(i for i in variant.items if i.question.id == "MOODLE-003")
    q = sel.question
    weights = dict(zip("abcde", (1 / 3, 1 / 3, -1 / 3, 1 / 3, -1 / 3), strict=True))
    for size in range(6):
        for chosen in itertools.combinations("abcde", size):
            moodle = min(max(0.0, sum(weights[c] for c in chosen)), 1.0) * q.points
            assert moodle == pytest.approx(score_question(q, list(chosen)).points, abs=1e-5)


# --- Strict export -----------------------------------------------------------------------------


def test_itslearning_package_cannot_be_exported_to_gift_and_all_problems_are_listed() -> None:
    result = validate_file(ITSLEARNING)
    variant = generate_variant(result)
    with pytest.raises(ExportError) as err:
        render_gift(variant)
    message = str(err.value)
    for needle in (
        "KOMPAT-003: multiple_choice with 'all_or_nothing'",
        "KOMPAT-006: short_answer is case sensitive",
        "KOMPAT-009: fill_blank has 2 blanks",
        "KOMPAT-010: matching with 'all_or_nothing'",
        "KOMPAT-011: ordering has no GIFT equivalent",
    ):
        assert needle in message, needle
    assert message.count("KOMPAT-009: fill_blank is case sensitive") == 1  # no duplicates
    assert "KOMPAT-001" not in message


@pytest.mark.parametrize(
    ("question", "fragment"),
    [
        (
            {"id": "W-1", "type": "multiple_choice", "scoring": "partial",
             "options": [{"id": f"o{i}", "text": f"o{i}"} for i in range(14)],
             "correct": [f"o{i}" for i in range(11)]},
            "11 correct options",
        ),
        (
            {"id": "W-2", "type": "short_answer", "case_sensitive": False, "correct": ["a*b"]},
            "wildcard",
        ),
        (
            {"id": "W-3", "type": "matching", "scoring": "partial",
             "pairs": [{"left": "a -> b", "right": "x"}, {"left": "c", "right": "y"}]},
            "'->'",
        ),
        (sc("W-4", options=[{"id": "a", "text": "%50%halv"}, {"id": "b", "text": "B"}]), "weight"),
        (
            sc("W-5", options=[{"id": "a", "text": "[html]fet"}, {"id": "b", "text": "B"}]),
            "format marker",
        ),
    ],
)  # fmt: skip
def test_unrepresentable_questions_abort(
    tmp_path: Path, question: dict[str, Any], fragment: str
) -> None:
    with pytest.raises(ExportError, match=re.escape(fragment)):
        render_gift(custom_variant(tmp_path, question))


def test_ten_correct_options_is_the_largest_exact_weight_besides_twenty(tmp_path: Path) -> None:
    q = {
        "id": "M-1", "type": "multiple_choice", "scoring": "partial",
        "options": [{"id": f"o{i}", "text": f"o{i}"} for i in range(12)],
        "correct": [f"o{i}" for i in range(10)],
    }  # fmt: skip
    parsed = by_name(custom_variant(tmp_path, q))["M-1"]
    assert sum(w for _t, w in parsed["answers"] if w > 0) == pytest.approx(1.0)


# --- Escaping ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "plain",
        "a:b#c=d{e}f~g",
        "back\\slash and \\: after",
        "ends with backslash\\",
        "line1\n\nline3",
        "\\n literal and real\nnewline",
        'åäö ÅÄÖ & < > "quotes"',
    ],
)
def test_escape_roundtrips_through_moodle_rules(text: str) -> None:
    assert moodle_post(moodle_pre(escape(text))).strip() == text.strip()
    assert "\n" not in escape(text)


# --- Report and CLI ----------------------------------------------------------------------------


def test_report_lists_points_and_says_not_verified() -> None:
    text = gift_report(moodle_variant()).render()
    assert "MOODLE-003: 3" in text and "MOODLE-007: 6" in text
    assert "NOT VERIFIED" in text
    assert "MOODLE-007" in text  # essay needs manual grading
    for secret in ("SELinux", "53", "htop"):
        assert secret not in text.replace("MOODLE-", "")


def run(*args: str) -> Any:
    return runner.invoke(app, [*args, "--root", str(ROOT)])


def test_cli_export_gift(tmp_path: Path) -> None:
    assert run("generate", str(MOODLE), "-o", str(tmp_path)).exit_code == 0
    result = run("export", str(MOODLE), "-f", "gift", "-o", str(tmp_path))
    assert result.exit_code == 0, result.output
    gift = next(tmp_path.glob("*.gift.txt"))
    raw = gift.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")  # UTF-8 without BOM
    raw.decode("utf-8")
    assert next(tmp_path.glob("*.gift.report.txt"))
    again = run("export", str(MOODLE), "-f", "gift", "-o", str(tmp_path))
    assert again.exit_code == 0 and gift.read_bytes() == raw


def test_cli_export_gift_aborts_without_writing_files(tmp_path: Path) -> None:
    assert run("generate", str(ITSLEARNING), "-o", str(tmp_path)).exit_code == 0
    result = run("export", str(ITSLEARNING), "-f", "gift", "-o", str(tmp_path))
    assert result.exit_code == 1
    assert "ordering has no GIFT equivalent" in result.output
    assert not list(tmp_path.glob("*.gift*"))
