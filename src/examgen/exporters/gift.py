"""GIFT export for Moodle (``doc/FORMAT.md`` §9.2).

GIFT is much less expressive than the YAML format, so the export is strict: a
question that Moodle cannot represent *with the same scoring* aborts the export.
The rules below were derived from Moodle's GIFT importer and grading code
(``question/format/gift/format.php``, ``question/type/multichoice/question.php``,
``question/engine/bank.php``) and are **not yet verified by a real import**.

===================  ==============================================================
single_choice        ``{=right ~wrong}``
multiple_choice      only ``scoring: partial``: every right option ``+100/n`` %,
                     every wrong option ``-100/n`` %, Moodle clamps the total to 0..1.
                     ``n`` must have an exact Moodle grade value (2..10, 20).
true_false           ``{T}`` / ``{F}``
short_answer         only ``case_sensitive: false`` (the importer always ignores case)
essay                ``{}``
fill_blank           exactly one blank (GIFT allows one gap per question), case-insensitive
matching             only ``scoring: partial`` (Moodle always gives partial credit)
ordering             not representable
===================  ==============================================================

GIFT has no per-question points; Moodle uses a default mark of 1 and the real mark is
set in the quiz. The points are written as comments and listed in the export report.
"""

from __future__ import annotations

import re

from ..generator import ExamVariant, SelectedQuestion
from ..models import (
    Essay,
    FillBlank,
    Matching,
    MultipleChoice,
    Option,
    Ordering,
    Question,
    ShortAnswer,
    SingleChoice,
    TrueFalse,
)
from . import ExportError, ExportReport
from .markdown import replace_blanks

# 100/n percent for n correct options; only values Moodle accepts as a grade.
_WEIGHTS = {
    2: "50", 3: "33.33333", 4: "25", 5: "20", 6: "16.66667",
    7: "14.28571", 8: "12.5", 9: "11.11111", 10: "10", 20: "5",
}  # fmt: skip

_ESCAPES = str.maketrans(
    {"\\": "\\\\", ":": "\\:", "#": "\\#", "=": "\\=", "{": "\\{", "}": "\\}", "~": "\\~"}
)
_PLACEHOLDER = re.compile(r"\{\{([A-Za-z][A-Za-z0-9_]*)\}\}")
_WEIGHT_LOOKALIKE = re.compile(r"^%\-*[0-9]{1,2}\.?[0-9]*%")
_FORMAT_MARKER = re.compile(r"^\[(html|plain|plaintext|moodle|markdown)\]", re.IGNORECASE)


def escape(text: str) -> str:
    """Escape GIFT control characters; newlines become ``\\n`` (a blank line ends a question)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    return text.translate(_ESCAPES).replace("\n", "\\n")


def _text_problem(text: str) -> str | None:
    stripped = text.strip()
    if _WEIGHT_LOOKALIKE.match(stripped):
        return f"text {stripped[:20]!r} would be read as an answer weight"
    if _FORMAT_MARKER.match(stripped):
        return f"text {stripped[:20]!r} would be read as a format marker"
    return None


# --- Checks ------------------------------------------------------------------------------------


def _problems(q: Question) -> list[str]:
    out: list[str] = []
    if isinstance(q, Ordering):
        out.append("ordering has no GIFT equivalent")
    elif isinstance(q, MultipleChoice):
        if q.scoring != "partial":
            out.append(
                "multiple_choice with 'all_or_nothing' cannot be expressed in Moodle "
                "(a subset of the right options always earns credit); use 'scoring: partial'"
            )
        elif len(q.correct) not in _WEIGHTS:
            out.append(
                f"{len(q.correct)} correct options: Moodle has no exact grade value for "
                f"1/{len(q.correct)} (supported: {sorted(_WEIGHTS)})"
            )
    elif isinstance(q, Matching):
        if q.scoring != "partial":
            out.append(
                "matching with 'all_or_nothing' cannot be expressed in Moodle (it always "
                "gives credit per correct pair); use 'scoring: partial'"
            )
        if any("->" in p.left for p in q.pairs):
            out.append("a left-hand matching text contains '->', which GIFT cannot escape")
    elif isinstance(q, ShortAnswer):
        if q.case_sensitive:
            out.append(
                "short_answer is case sensitive but Moodle's GIFT import always ignores case; "
                "set 'case_sensitive: false'"
            )
        out += _wildcards(q.correct)
    elif isinstance(q, FillBlank):
        if len(q.blanks) != 1:
            out.append(f"fill_blank has {len(q.blanks)} blanks; GIFT supports one gap per question")
        for blank in q.blanks.values():
            if blank.case_sensitive:
                out.append(
                    "fill_blank is case sensitive but Moodle's GIFT import always ignores case; "
                    "set 'case_sensitive: false'"
                )
            out += _wildcards(blank.correct)

    texts = [q.question]
    if isinstance(q, SingleChoice | MultipleChoice):
        texts += [o.text for o in q.options]
    elif isinstance(q, Matching):
        texts += [p.left for p in q.pairs] + [p.right for p in q.pairs]
    for text in texts[1:]:
        if (problem := _text_problem(text)) is not None:
            out.append(problem)
    return list(dict.fromkeys(out))


def _wildcards(answers: list[str]) -> list[str]:
    if any("*" in a for a in answers):
        return ["an accepted answer contains '*', which Moodle treats as a wildcard"]
    problems = [p for a in answers if (p := _text_problem(a))]
    return problems


def check_exportable(variant: ExamVariant) -> None:
    """Abort with every problem at once when something cannot be represented in GIFT."""
    problems = [
        f"question {item.question.id}: {problem}"
        for item in variant.items
        for problem in _problems(item.question)
    ]
    if problems:
        raise ExportError("cannot export to GIFT:\n" + "\n".join(f"  - {p}" for p in problems))


# --- Rendering ---------------------------------------------------------------------------------


def _prefix(q: Question) -> str:
    return f"::{escape(q.id)}::[markdown]"


def _answers(sel: SelectedQuestion) -> list[str]:
    q = sel.question
    if isinstance(q, SingleChoice):
        return [
            f"{'=' if o.id == q.correct else '~'}{escape(o.text)}" for o in _ordered_options(sel)
        ]
    assert isinstance(q, MultipleChoice)
    weight = _WEIGHTS[len(q.correct)]
    return [
        f"~%{'' if o.id in q.correct else '-'}{weight}%{escape(o.text)}"
        for o in _ordered_options(sel)
    ]


def _ordered_options(sel: SelectedQuestion) -> list[Option]:
    q = sel.question
    assert isinstance(q, SingleChoice | MultipleChoice) and sel.order is not None
    by_id = {o.id: o for o in q.options}
    return [by_id[i] for i in sel.order]


def _render_question(sel: SelectedQuestion) -> str:
    q = sel.question
    head = f"// {q.id}: {q.points} point(s), {q.type}\n"
    if isinstance(q, FillBlank):
        (blank,) = q.blanks.values()
        marker = ""
        text = replace_blanks(q.question, marker)
        accepted = " ".join(f"={escape(a.strip())}" for a in blank.correct)
        body = escape(text).replace(marker, "{" + accepted + "}")
        return f"{head}{_prefix(q)}{body}\n"
    text = escape(q.question)
    if isinstance(q, SingleChoice | MultipleChoice):
        lines = "\n".join(_answers(sel))
        return f"{head}{_prefix(q)}{text} {{\n{lines}\n}}\n"
    if isinstance(q, TrueFalse):
        return f"{head}{_prefix(q)}{text} {{{'T' if q.correct else 'F'}}}\n"
    if isinstance(q, ShortAnswer):
        lines = "\n".join(f"={escape(a.strip())}" for a in q.correct)
        return f"{head}{_prefix(q)}{text} {{\n{lines}\n}}\n"
    if isinstance(q, Essay):
        return f"{head}{_prefix(q)}{text} {{}}\n"
    assert isinstance(q, Matching)
    lines = "\n".join(f"={escape(p.left)} -> {escape(p.right)}" for p in q.pairs)
    return f"{head}{_prefix(q)}{text} {{\n{lines}\n}}\n"


def render_gift(variant: ExamVariant) -> str:
    """The GIFT file for a variant. Raises :class:`ExportError`."""
    check_exportable(variant)
    exam = variant.exam.exam
    header = (
        f"// {exam.title} ({variant.manifest.artifact_id})\n"
        "// Contains the correct answers: do not share with students.\n"
        "// GIFT has no per-question points; set the marks in the quiz (see the export report).\n"
    )
    return header + "\n" + "\n".join(_render_question(sel) for sel in variant.items)


def gift_report(variant: ExamVariant) -> ExportReport:
    exam = variant.exam
    report = ExportReport(
        "gift", variant.manifest.artifact_id, len(variant.items), variant.total_points
    )
    marks = ", ".join(f"{i.question.id}: {i.question.points}" for i in variant.items)
    report.manual_actions.append(
        "Points are not part of GIFT; Moodle gives every question the default mark 1. "
        "Set the maximum marks in the quiz: " + marks + "."
    )
    report.manual_actions.append(
        "Import the file in Moodle's question bank (Import > GIFT format, UTF-8) and add the "
        "questions to a quiz in the order of the file; the order is not stored in GIFT."
    )
    settings = exam.settings
    if settings and settings.duration:
        report.manual_actions.append(
            f"Duration {settings.duration} min: set the time limit in the quiz settings."
        )
    report.manual_actions.append(
        f"Attempts ({settings.attempts if settings else 1}) and grade limits: set them in the quiz."
    )
    essays = [i.question.id for i in variant.items if isinstance(i.question, Essay)]
    if essays:
        report.manual_actions.append(
            "Essay questions are graded manually in Moodle: " + ", ".join(essays)
            + ". Criteria and model answers are not exported; use the teacher key."
        )  # fmt: skip
    report.notes += [
        "Answer order is decided by Moodle's own shuffle setting, so the letters in the "
        "teacher key only match the Moodle quiz when shuffling is off.",
        "Question texts are marked as Markdown; check how code blocks render in Moodle.",
        "Right-hand texts in matching questions are plain text in Moodle: Markdown formatting "
        "is shown literally.",
        "Text answers: Moodle ignores case for imported short answers; whitespace handling "
        "must be verified.",
        "Multiple answers use +100/n % for each right and -100/n % for each wrong option; "
        "Moodle clamps the total at 0 (verify with a real import).",
        "The file contains the correct answers. It is a teacher artifact: do not share it with "
        "students.",
        "NOT VERIFIED: this export has not been imported into Moodle yet.",
    ]
    return report
