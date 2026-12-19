"""Statistics over questions (``examgen stats``)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .models import Exam, Question, QuestionBank
from .validator import ValidationResult, rule_matches

NONE_LABEL = "(none)"


@dataclass(frozen=True)
class QuestionStats:
    count: int
    points: int
    by_type: dict[str, int]
    by_category: dict[str, int]
    by_difficulty: dict[str, int]
    estimated_seconds: int
    with_estimate: int


@dataclass(frozen=True)
class RuleStats:
    index: int
    requested: int
    matching: int


def question_stats(questions: Sequence[Question]) -> QuestionStats:
    times = [q.estimated_time for q in questions if q.estimated_time]
    return QuestionStats(
        count=len(questions),
        points=sum(q.points for q in questions),
        by_type=dict(sorted(Counter(q.type for q in questions).items())),
        by_category=dict(sorted(Counter(q.category or NONE_LABEL for q in questions).items())),
        by_difficulty=dict(sorted(Counter(q.difficulty or NONE_LABEL for q in questions).items())),
        estimated_seconds=sum(times),
        with_estimate=len(times),
    )


def rule_stats(exam: Exam, pool: Sequence[Question]) -> list[RuleStats]:
    """How many questions each selection rule can match on its own."""
    assert exam.selection is not None
    return [
        RuleStats(i, r.count, sum(rule_matches(r, q) for q in pool))
        for i, r in enumerate(exam.selection)
    ]


def _table(title: str, rows: dict[str, int]) -> list[str]:
    width = max((len(k) for k in rows), default=0)
    return [f"{title}:", *(f"  {k:<{width}}  {v}" for k, v in rows.items())]


def format_stats(result: ValidationResult) -> str:
    """Human-readable statistics for a validated bank or exam."""
    doc = result.document
    rules: list[RuleStats] = []
    if isinstance(doc, QuestionBank):
        heading = f"Bank {doc.bank.id!r}: {doc.bank.title}"
        questions: list[Question] = list(doc.questions)
        scope = "questions"
    else:
        assert isinstance(doc, Exam)
        heading = f"Exam {doc.exam.id!r}: {doc.exam.title}"
        if doc.questions is not None:
            questions, scope = list(doc.questions), "questions"
        else:
            questions = [q for rb in result.banks for q in rb.bank.questions]
            scope = f"questions available in {len(result.banks)} bank(s)"
            rules = rule_stats(doc, questions)

    s = question_stats(questions)
    lines = [heading, f"{s.count} {scope}, {s.points} points"]
    if s.with_estimate:
        minutes = s.estimated_seconds / 60
        lines.append(
            f"Estimated answer time: {minutes:.1f} min ({s.with_estimate} of {s.count} "
            "questions have an estimate)"
        )
    lines += ["", *_table("Types", s.by_type), "", *_table("Categories", s.by_category)]
    lines += ["", *_table("Difficulty", s.by_difficulty)]
    if rules:
        lines += ["", "Selection rules (requested / matching on their own):"]
        lines += [f"  [{r.index}] {r.requested} / {r.matching}" for r in rules]
        lines.append(f"Requested in total: {sum(r.requested for r in rules)} questions")
    return "\n".join(lines)
