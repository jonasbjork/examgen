"""Markdown export: a student version and a separate teacher key.

Both are rendered from the same :class:`~examgen.generator.ExamVariant`, so
question numbers and answer order always agree. The student version contains no
answers, scoring rules, assessment criteria, explanations or private metadata
(question IDs, categories, tags). Question text is copied as written; it is data
and is never executed.
"""

from __future__ import annotations

import re
import string
from dataclasses import dataclass

from ..generator import ExamVariant, SelectedQuestion
from ..models import (
    Essay,
    FillBlank,
    Matching,
    MultipleChoice,
    Ordering,
    ShortAnswer,
    SingleChoice,
    TrueFalse,
)
from . import ExportError, ExportReport

_LINE = r"\_\_\_\_\_\_\_\_\_\_"
_FENCE_OPEN = re.compile(r"^(`{3,}|~{3,})")
_CODE_SPAN = re.compile(r"(`+).+?\1")
_PLACEHOLDER = re.compile(r"\{\{[A-Za-z][A-Za-z0-9_]*\}\}")
LETTERS = string.ascii_uppercase


@dataclass(frozen=True)
class _Strings:
    exam_time: str
    minutes: str
    total_points: str
    questions: str
    question: str
    points: str
    choose_one: str
    choose_many: str
    true: str
    false: str
    answer: str
    match_hint: str
    order_hint: str
    variant: str
    # teacher
    key_title: str
    correct: str
    accepted: str
    case_sensitive: str
    case_insensitive: str
    explanation: str
    criteria: str
    criterion: str
    model_answer: str
    scoring: str
    all_or_nothing: str
    partial_multiple: str
    partial_blanks: str
    partial_pairs: str
    partial_positions: str
    manual: str
    overview: str
    type: str
    grading: str
    from_points: str
    metadata: str
    blank: str
    privacy: str


SV = _Strings(
    exam_time="Provtid", minutes="minuter", total_points="Totalt", questions="frågor",
    question="Fråga", points="poäng", choose_one="Välj ett alternativ.",
    choose_many="Välj alla alternativ som stämmer.", true="Sant", false="Falskt", answer="Svar",
    match_hint="Skriv bokstaven för rätt alternativ efter varje nummer.",
    order_hint="Skriv bokstäverna i rätt ordning.", variant="Variant",
    key_title="Lärarfacit", correct="Rätt svar", accepted="Godkända svar",
    case_sensitive="skiftlägeskänsligt", case_insensitive="skiftläge ignoreras",
    explanation="Förklaring", criteria="Bedömningskriterier", criterion="Kriterium",
    model_answer="Modellsvar", scoring="Poängregel", all_or_nothing="Allt eller inget.",
    partial_multiple="Delpoäng: poäng × max(0, (valda rätta − valda felaktiga) / antal rätta).",
    partial_blanks="Delpoäng: lika stor andel per korrekt lucka.",
    partial_pairs="Delpoäng: lika stor andel per korrekt par.",
    partial_positions="Delpoäng: lika stor andel per alternativ på rätt plats.",
    manual="Bedöms manuellt.", overview="Översikt", type="Typ", grading="Betygsgränser",
    from_points="från", metadata="Metadata", blank="Lucka",
    privacy="Innehåller rätta svar. Dela inte med studerande.",
)  # fmt: skip

EN = _Strings(
    exam_time="Time", minutes="minutes", total_points="Total", questions="questions",
    question="Question", points="points", choose_one="Choose one option.",
    choose_many="Choose all options that apply.", true="True", false="False", answer="Answer",
    match_hint="Write the letter of the matching option after each number.",
    order_hint="Write the letters in the correct order.", variant="Variant",
    key_title="Teacher key", correct="Correct answer", accepted="Accepted answers",
    case_sensitive="case sensitive", case_insensitive="case ignored",
    explanation="Explanation", criteria="Assessment criteria", criterion="Criterion",
    model_answer="Model answer", scoring="Scoring", all_or_nothing="All or nothing.",
    partial_multiple="Partial credit: points × max(0, (correct chosen − wrong chosen) "
    "/ number correct).",
    partial_blanks="Partial credit: equal share per correct blank.",
    partial_pairs="Partial credit: equal share per correct pair.",
    partial_positions="Partial credit: equal share per item in the correct position.",
    manual="Assessed manually.", overview="Overview", type="Type", grading="Grade limits",
    from_points="from", metadata="Metadata", blank="Blank",
    privacy="Contains the correct answers. Do not share with students.",
)  # fmt: skip

_STRINGS = {"sv": SV, "en": EN}


def _strings(language: str) -> _Strings:
    key = language.split("-")[0].lower()
    if key not in _STRINGS:
        raise ExportError(f"no Markdown labels are defined for language {language!r}")
    return _STRINGS[key]


# --- Text helpers ------------------------------------------------------------------------------


def _sub_outside_code_spans(line: str, repl: str) -> str:
    out: list[str] = []
    pos = 0
    for m in _CODE_SPAN.finditer(line):
        out.append(_PLACEHOLDER.sub(lambda _m: repl, line[pos : m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_PLACEHOLDER.sub(lambda _m: repl, line[pos:]))
    return "".join(out)


def replace_blanks(text: str, repl: str) -> str:
    """Replace ``{{name}}`` outside fenced and inline code."""
    out: list[str] = []
    fence: str | None = None
    for line in text.split("\n"):
        stripped = line.strip()
        if fence is None:
            m = _FENCE_OPEN.match(stripped)
            if m:
                fence = m.group(1)
                out.append(line)
            else:
                out.append(_sub_outside_code_spans(line, repl))
        else:
            out.append(line)
            if set(stripped) == {fence[0]} and len(stripped) >= len(fence):
                fence = None
    return "\n".join(out)


def _indent(text: str, prefix: str = "  ") -> str:
    """Indent continuation lines so multi-line text stays inside its list item."""
    first, *rest = text.split("\n")
    return "\n".join([first, *(prefix + line if line else line for line in rest)])


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in text.strip("\n").split("\n"))


def _letter(i: int) -> str:
    if i >= len(LETTERS):
        raise ExportError("more than 26 answer options are not supported in Markdown export")
    return LETTERS[i]


def _fmt_points(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


# --- Student version ---------------------------------------------------------------------------


def _options_in_order(sel: SelectedQuestion) -> list[tuple[str, str, str]]:
    """``(letter, option id, text)`` in presentation order."""
    q = sel.question
    assert isinstance(q, SingleChoice | MultipleChoice) and sel.order is not None
    texts = {o.id: o.text for o in q.options}
    return [(_letter(i), oid, texts[oid]) for i, oid in enumerate(sel.order)]


def _student_body(sel: SelectedQuestion, s: _Strings) -> list[str]:
    q = sel.question
    if isinstance(q, FillBlank):
        return [replace_blanks(q.question.strip("\n"), _LINE)]
    parts = [q.question.strip("\n")]
    if isinstance(q, SingleChoice | MultipleChoice):
        hint = s.choose_many if isinstance(q, MultipleChoice) else s.choose_one
        parts.append(f"*{hint}*")
        parts.append(
            "\n".join(f"- **{ltr}.** {_indent(text)}" for ltr, _id, text in _options_in_order(sel))
        )
    elif isinstance(q, TrueFalse):
        parts.append(f"- [ ] {s.true}\n- [ ] {s.false}")
    elif isinstance(q, ShortAnswer):
        parts.append(f"**{s.answer}:** {_LINE}")
    elif isinstance(q, Essay):
        parts.append(f"**{s.answer}:**\n\n&nbsp;\n\n&nbsp;\n\n&nbsp;")
    elif isinstance(q, Matching):
        assert sel.order is not None
        left = "\n".join(f"{i}. {_indent(p.left, '   ')}" for i, p in enumerate(q.pairs, 1))
        right = "\n".join(f"- **{_letter(i)}.** {_indent(t)}" for i, t in enumerate(sel.order))
        answers = "  ".join(f"{i} → {_LINE}" for i in range(1, len(q.pairs) + 1))
        parts += [f"*{s.match_hint}*", left, right, answers]
    elif isinstance(q, Ordering):
        assert sel.order is not None
        items = "\n".join(f"- **{_letter(i)}.** {_indent(t)}" for i, t in enumerate(sel.order))
        parts += [f"*{s.order_hint}*", items, f"**{s.answer}:** {_LINE}"]
    return parts


def render_student(variant: ExamVariant) -> str:
    exam = variant.exam.exam
    s = _strings(exam.language)
    settings = variant.exam.settings
    lines = [f"# {exam.title}", ""]
    if exam.description:
        lines += [exam.description.strip("\n"), ""]
    facts = [f"{s.total_points}: {variant.total_points} {s.points}"]
    if settings and settings.duration:
        facts.insert(0, f"{s.exam_time}: {settings.duration} {s.minutes}")
    lines += ["  \n".join(facts), "", "---", ""]
    for n, sel in enumerate(variant.items, 1):
        q = sel.question
        lines += [f"## {s.question} {n} ({q.points} {s.points})", ""]
        for part in _student_body(sel, s):
            lines += [part, ""]
    lines += ["---", "", f"*{s.variant}: {variant.manifest.artifact_id}*", ""]
    return "\n".join(lines)


# --- Teacher key -------------------------------------------------------------------------------


def _scoring_rule(q: object, s: _Strings) -> str | None:
    if isinstance(q, Essay):
        return s.manual
    scoring = getattr(q, "scoring", None)
    if scoring == "partial":
        return {
            MultipleChoice: s.partial_multiple,
            FillBlank: s.partial_blanks,
            Matching: s.partial_pairs,
            Ordering: s.partial_positions,
        }[type(q)]
    return s.all_or_nothing


def _accepted(values: list[str], case_sensitive: bool, s: _Strings) -> str:
    flag = s.case_sensitive if case_sensitive else s.case_insensitive
    return ", ".join(f"`{v.strip()}`" for v in values) + f" ({flag})"


def _teacher_answer(sel: SelectedQuestion, s: _Strings) -> list[str]:
    q = sel.question
    out: list[str] = []
    if isinstance(q, SingleChoice | MultipleChoice):
        correct = {q.correct} if isinstance(q, SingleChoice) else set(q.correct)
        rows = [
            f"- **{ltr}.** {_indent(text)} (`{oid}`)"
            for ltr, oid, text in _options_in_order(sel)
            if oid in correct
        ]
        out.append(f"**{s.correct}:**\n\n" + "\n".join(rows))
    elif isinstance(q, TrueFalse):
        out.append(f"**{s.correct}:** {s.true if q.correct else s.false}")
    elif isinstance(q, ShortAnswer):
        out.append(f"**{s.accepted}:** {_accepted(q.correct, q.case_sensitive, s)}")
    elif isinstance(q, FillBlank):
        rows = [
            f"- {s.blank} `{name}`: {_accepted(b.correct, b.case_sensitive, s)}"
            for name, b in q.blanks.items()
        ]
        out.append(f"**{s.correct}:**\n\n" + "\n".join(rows))
    elif isinstance(q, Matching):
        assert sel.order is not None
        position = {text: _letter(i) for i, text in enumerate(sel.order)}
        rows = [
            f"- {i} {_indent(p.left)} → **{position[p.right]}.** {_indent(p.right)}"
            for i, p in enumerate(q.pairs, 1)
        ]
        out.append(f"**{s.correct}:**\n\n" + "\n".join(rows))
    elif isinstance(q, Ordering):
        assert sel.order is not None
        position = {text: _letter(i) for i, text in enumerate(sel.order)}
        rows = [f"{i}. **{position[t]}.** {_indent(t, '   ')}" for i, t in enumerate(q.items, 1)]
        out.append(f"**{s.correct}:**\n\n" + "\n".join(rows))
    elif isinstance(q, Essay):
        rows = [f"| {c.description} | {c.points} |" for c in q.assessment.criteria]
        table = [f"| {s.criterion} | {s.points.capitalize()} |", "|---|---:|", *rows]
        out.append(f"**{s.criteria}:**\n\n" + "\n".join(table))
        if q.assessment.model_answer:
            out.append(f"**{s.model_answer}:**\n\n{_quote(q.assessment.model_answer)}")
    return out


def render_teacher(variant: ExamVariant) -> str:
    exam = variant.exam.exam
    s = _strings(exam.language)
    lines = [f"# {s.key_title}: {exam.title}", "", f"*{s.privacy}*", ""]
    lines += [
        f"{s.variant}: `{variant.manifest.artifact_id}` (seed {variant.manifest.seed})  ",
        f"{s.total_points}: {variant.total_points} {s.points}, {len(variant.items)} {s.questions}",
        "",
    ]
    grading = variant.exam.grading
    if grading:
        lines += [f"## {s.grading}", ""]
        for grade, limit in sorted(grading.thresholds.items(), key=lambda kv: kv[1]):
            needed = variant.total_points * limit / 100
            lines.append(f"- {grade}: {s.from_points} {limit}% ({_fmt_points(needed)} {s.points})")
        lines.append("")

    lines += [
        f"## {s.overview}",
        "",
        f"| # | ID | {s.type} | {s.points.capitalize()} |",
        "|--:|---|---|--:|",
    ]
    for n, sel in enumerate(variant.items, 1):
        lines.append(f"| {n} | {sel.question.id} | {sel.question.type} | {sel.question.points} |")
    lines.append("")

    for n, sel in enumerate(variant.items, 1):
        q = sel.question
        lines += [f"## {s.question} {n}: {q.id} ({q.points} {s.points})", ""]
        lines += [q.question.strip("\n"), ""]
        for part in _teacher_answer(sel, s):
            lines += [part, ""]
        rule = _scoring_rule(q, s)
        if rule:
            lines += [f"**{s.scoring}:** {rule}", ""]
        if q.explanation:
            lines += [f"**{s.explanation}:**", "", _quote(q.explanation), ""]
        meta = [
            f"{k}: {v}"
            for k, v in (
                ("category", q.category),
                ("difficulty", q.difficulty),
                ("bloom", q.bloom),
                ("outcomes", ", ".join(q.learning_outcomes or [])),
                ("tags", ", ".join(q.tags or [])),
                ("bank", sel.bank),
            )
            if v
        ]
        if meta:
            lines += [f"*{s.metadata}: " + "; ".join(meta) + "*", ""]
    return "\n".join(lines)


def student_report(variant: ExamVariant) -> ExportReport:
    report = ExportReport(
        "markdown", variant.manifest.artifact_id, len(variant.items), variant.total_points
    )
    report.notes += [
        "The student version contains no answers, scoring rules, assessment criteria, "
        "explanations, question IDs, categories or tags.",
        "Question order and answer order match the teacher key of the same variant.",
        "Settings such as attempts and grade limits are not shown to students; duration and "
        "total points are.",
    ]
    return report
