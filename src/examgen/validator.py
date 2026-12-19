"""Validation of question banks and exams.

Structure is checked by the Pydantic models; this module adds the semantic rules
from ``doc/FORMAT.md`` §10 and collects all problems instead of stopping at the
first one. Messages name the question ID and field but never print answer data,
so they are safe to show in logs.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .loader import LoadError, find_project_root, load_yaml_file, resolve_within_root
from .models import (
    NAME_PATTERN,
    Document,
    Essay,
    Exam,
    FillBlank,
    Grading,
    Matching,
    MultipleChoice,
    Ordering,
    Question,
    QuestionBank,
    SelectionRule,
    ShortAnswer,
    SingleChoice,
)

_QUESTION_TYPES = {
    "single_choice",
    "multiple_choice",
    "true_false",
    "short_answer",
    "essay",
    "fill_blank",
    "matching",
    "ordering",
}


@dataclass(frozen=True)
class Issue:
    file: str
    location: str
    message: str

    def __str__(self) -> str:
        where = f"{self.file}: {self.location}: " if self.location else f"{self.file}: "
        return where + self.message


@dataclass
class ResolvedBank:
    path: Path
    bank: QuestionBank


@dataclass
class ValidationResult:
    file: Path
    issues: list[Issue] = field(default_factory=list)
    document: Document | None = None
    banks: list[ResolvedBank] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues and self.document is not None


# --- Text helpers ------------------------------------------------------------------------------


def prose_outside_code(text: str) -> str:
    """Markdown text with fenced code blocks and inline code removed."""
    kept: list[str] = []
    fence: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if fence is None:
            m = re.match(r"^(`{3,}|~{3,})", stripped)
            if m:
                fence = m.group(1)
                continue
            kept.append(line)
        elif stripped.startswith(fence[0] * len(fence)) and set(stripped) == {fence[0]}:
            fence = None
    return re.sub(r"(`+).+?\1", "", "\n".join(kept))


_RAW_HTML_RE = re.compile(r"</?[A-Za-z][^<>]*>|<!--")
_AUTOLINK_RE = re.compile(r"^<[A-Za-z][A-Za-z0-9+.-]*:[^\s<>]*>$")


def has_raw_html(text: str) -> bool:
    return any(
        not _AUTOLINK_RE.match(m.group(0)) for m in _RAW_HTML_RE.finditer(prose_outside_code(text))
    )


_PLACEHOLDER_RE = re.compile(r"\{\{(.*?)\}\}")


def blank_placeholders(text: str) -> list[str]:
    """Raw contents of every ``{{...}}`` outside code, in order."""
    return _PLACEHOLDER_RE.findall(prose_outside_code(text))


# --- Per-question rules ------------------------------------------------------------------------


def _text_fields(q: Question) -> Iterable[tuple[str, str]]:
    yield "question", q.question
    if q.explanation:
        yield "explanation", q.explanation
    if isinstance(q, SingleChoice | MultipleChoice):
        for i, o in enumerate(q.options):
            yield f"options[{i}].text", o.text
    elif isinstance(q, Matching):
        for i, p in enumerate(q.pairs):
            yield f"pairs[{i}].left", p.left
            yield f"pairs[{i}].right", p.right
    elif isinstance(q, Ordering):
        for i, item in enumerate(q.items):
            yield f"items[{i}]", item
    elif isinstance(q, Essay):
        for i, c in enumerate(q.assessment.criteria):
            yield f"assessment.criteria[{i}].description", c.description
        if q.assessment.model_answer:
            yield "assessment.model_answer", q.assessment.model_answer


def _duplicates(values: Iterable[str]) -> list[str]:
    return [v for v, n in Counter(values).items() if n > 1]


def question_problems(q: Question) -> list[tuple[str, str]]:
    """Semantic problems in one question as ``(field, message)`` pairs."""
    out: list[tuple[str, str]] = []

    for name, text in _text_fields(q):
        if has_raw_html(text):
            out.append((name, "raw HTML is not allowed; put code in backticks or a code block"))

    if isinstance(q, SingleChoice | MultipleChoice):
        ids = [o.id for o in q.options]
        for dup in _duplicates(ids):
            out.append(("options", f"duplicate option id {dup!r}"))
        known = set(ids)
        if isinstance(q, SingleChoice):
            if q.correct not in known:
                out.append(("correct", "refers to an option id that does not exist"))
        else:
            for dup in _duplicates(q.correct):
                out.append(("correct", f"option id {dup!r} is listed more than once"))
            for cid in dict.fromkeys(q.correct):
                if cid not in known:
                    out.append(("correct", f"option id {cid!r} does not exist"))
            if len(set(q.correct) & known) >= len(known):
                out.append(("correct", "at least one option must be incorrect"))

    elif isinstance(q, Essay):
        total = sum(c.points for c in q.assessment.criteria)
        if total != q.points:
            out.append(
                ("assessment.criteria", f"criteria points sum to {total}, question has {q.points}")
            )

    elif isinstance(q, FillBlank):
        names = blank_placeholders(q.question)
        bad = [n for n in names if not re.fullmatch(NAME_PATTERN, n)]
        for n in bad:
            out.append(("question", f"invalid blank name {{{{{n}}}}}"))
        valid = [n for n in names if n not in bad]
        for dup in _duplicates(valid):
            out.append(("question", f"blank {{{{{dup}}}}} appears more than once"))
        for n in dict.fromkeys(valid):
            if n not in q.blanks:
                out.append(("question", f"blank {{{{{n}}}}} has no entry in 'blanks'"))
        for n in q.blanks:
            if n not in valid:
                out.append(("blanks", f"blank {n!r} is defined but not used in the question"))

    elif isinstance(q, Matching):
        for dup in _duplicates(p.left for p in q.pairs):
            out.append(("pairs", f"left value {dup!r} is used more than once"))
        for dup in _duplicates(p.right for p in q.pairs):
            out.append(("pairs", f"right value {dup!r} is used more than once"))

    elif isinstance(q, Ordering):
        for dup in _duplicates(q.items):
            out.append(("items", f"item {dup!r} is listed more than once"))

    elif isinstance(q, ShortAnswer):
        pass  # Structure (non-empty list of non-blank strings) is enforced by the model.

    return out


# --- Document-level rules ----------------------------------------------------------------------


def grading_problems(grading: Grading) -> list[str]:
    out: list[str] = []
    values = list(grading.thresholds.values())
    if values[0] != 0:
        out.append("the lowest threshold (listed first) must be 0")
    if grading.thresholds.get("IG", 0) != 0:
        out.append("threshold 'IG' must be 0")
    if any(b <= a for a, b in zip(values, values[1:], strict=False)):
        out.append("thresholds must be strictly increasing in the order listed")
    return out


def rule_matches(rule: SelectionRule, q: Question) -> bool:
    """Whether a question passes all filters of a selection rule (logical AND)."""
    if rule.category is not None and q.category != rule.category:
        return False
    if rule.type is not None and q.type != rule.type:
        return False
    if rule.exclude_types is not None and q.type in rule.exclude_types:
        return False
    if rule.difficulty is not None and q.difficulty != rule.difficulty:
        return False
    if rule.bloom is not None and q.bloom != rule.bloom:
        return False
    if rule.tags is not None and not set(rule.tags) <= set(q.tags or []):
        return False
    return not (
        rule.learning_outcomes is not None
        and not set(rule.learning_outcomes) <= set(q.learning_outcomes or [])
    )


def selection_problems(rules: list[SelectionRule], pool: list[Question]) -> list[tuple[str, str]]:
    """Necessary conditions for a selection to succeed.

    Checks that each rule has enough matching questions on its own and that the
    rules together do not ask for more questions than the union of all matches.
    Because rules are applied top-down with random picks, the generator reports
    the exact shortfall for a concrete run.
    """
    out: list[tuple[str, str]] = []
    matched: set[str] = set()
    for i, rule in enumerate(rules):
        ids = {q.id for q in pool if rule_matches(rule, q)}
        matched |= ids
        if len(ids) < rule.count:
            out.append(
                (f"selection[{i}]", f"asks for {rule.count} questions, only {len(ids)} match")
            )
    wanted = sum(r.count for r in rules)
    if len(matched) < wanted and not out:
        out.append(
            (
                "selection",
                f"rules ask for {wanted} unique questions, only {len(matched)} match any rule",
            )
        )
    return out


# --- Orchestration -----------------------------------------------------------------------------


def _format_loc(loc: tuple[int | str, ...], data: Any) -> str:
    """Readable location for a Pydantic error, naming questions by ID."""
    parts: list[str] = []
    i = 0
    while i < len(loc):
        seg = loc[i]
        if seg == "questions" and i + 1 < len(loc) and isinstance(loc[i + 1], int):
            idx = loc[i + 1]
            qid = None
            try:
                qid = data["questions"][idx].get("id")
            except (KeyError, IndexError, TypeError, AttributeError):
                pass
            parts.append(f"questions[{idx}]" + (f" ({qid})" if isinstance(qid, str) else ""))
            i += 2
            if i < len(loc) and loc[i] in _QUESTION_TYPES:
                i += 1  # skip the discriminator tag Pydantic inserts
            continue
        parts.append(f"[{seg}]" if isinstance(seg, int) else str(seg))
        i += 1
    return ".".join(parts).replace(".[", "[")


def _structure_issues(exc: ValidationError, data: Any, file: str) -> list[Issue]:
    issues = []
    for err in exc.errors(include_input=False, include_url=False):
        msg = err["msg"].removeprefix("Value error, ")
        issues.append(Issue(file, _format_loc(err["loc"], data), msg))
    return issues


def _question_issues(questions: list[Question], file: str, prefix: str = "") -> list[Issue]:
    issues: list[Issue] = []
    for dup in _duplicates(q.id for q in questions):
        issues.append(Issue(file, prefix + "questions", f"duplicate question id {dup!r}"))
    for i, q in enumerate(questions):
        for fld, msg in question_problems(q):
            issues.append(Issue(file, f"{prefix}questions[{i}] ({q.id}).{fld}", msg))
    return issues


def parse_document(data: Any, file: str) -> tuple[Document | None, list[Issue]]:
    """Validate parsed YAML as a bank or an exam (structure and semantics)."""
    if not isinstance(data, dict):
        return None, [Issue(file, "", "the document must be a YAML mapping")]
    has_bank, has_exam = "bank" in data, "exam" in data
    if has_bank and has_exam:
        return None, [Issue(file, "", "a file contains either 'bank' or 'exam', not both")]
    if not has_bank and not has_exam:
        return None, [Issue(file, "", "missing 'bank' or 'exam' section")]

    model = QuestionBank if has_bank else Exam
    try:
        doc: Document = model.model_validate(data)
    except ValidationError as exc:
        return None, _structure_issues(exc, data, file)

    issues: list[Issue] = []
    if isinstance(doc, QuestionBank):
        issues += _question_issues(doc.questions, file)
    else:
        if doc.questions is not None:
            issues += _question_issues(doc.questions, file)
        if doc.grading is not None:
            issues += [Issue(file, "grading.thresholds", m) for m in grading_problems(doc.grading)]
    return (doc if not issues else None), issues


def validate_file(path: str | Path, root: str | Path | None = None) -> ValidationResult:
    """Load and fully validate a bank or exam file, including referenced banks."""
    p = Path(path)
    result = ValidationResult(file=p)
    name = str(p)
    try:
        data = load_yaml_file(p)
    except LoadError as exc:
        result.issues.append(Issue(name, "", str(exc).removeprefix(f"{p}: ")))
        return result

    doc, issues = parse_document(data, name)
    result.issues += issues
    if doc is None:
        return result
    result.document = doc

    if isinstance(doc, Exam) and doc.banks is not None:
        assert doc.selection is not None
        project_root = Path(root).resolve() if root else find_project_root(p)
        _validate_banks(result, doc, project_root)
    if result.issues:
        result.document = None
    return result


def _validate_banks(result: ValidationResult, exam: Exam, project_root: Path) -> None:
    assert exam.banks is not None and exam.selection is not None
    name = str(result.file)
    base = result.file.resolve().parent
    seen_ids: dict[str, str] = {}
    pool: list[Question] = []

    for i, ref in enumerate(exam.banks):
        loc = f"banks[{i}]"
        try:
            bank_path = resolve_within_root(ref, project_root, base=base)
            data = load_yaml_file(bank_path)
        except LoadError as exc:
            result.issues.append(Issue(name, loc, str(exc)))
            continue
        shown = str(bank_path.relative_to(project_root))
        doc, issues = parse_document(data, shown)
        if doc is not None and not isinstance(doc, QuestionBank):
            result.issues.append(Issue(name, loc, f"{ref!r} is an exam, not a question bank"))
            continue
        if doc is None:
            result.issues += [Issue(name, loc, f"{ref!r} is invalid"), *issues]
            continue
        result.banks.append(ResolvedBank(bank_path, doc))
        for q in doc.questions:
            if q.id in seen_ids:
                result.issues.append(
                    Issue(
                        name,
                        loc,
                        f"question id {q.id!r} exists in both {seen_ids[q.id]} and {shown}",
                    )
                )
            else:
                seen_ids[q.id] = shown
                pool.append(q)

    if not result.issues:
        for loc, msg in selection_problems(exam.selection, pool):
            result.issues.append(Issue(name, loc, msg))
