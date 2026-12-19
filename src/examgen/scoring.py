"""Platform-independent scoring (``doc/FORMAT.md`` §5 and §8).

Answers are expressed with stable identifiers, never with display positions:

=================  ==========================================================
single_choice      option id, or ``None`` when unanswered
multiple_choice    iterable of option ids (empty or ``None`` = unanswered)
true_false         ``bool`` or ``None``
short_answer       ``str`` or ``None``
essay              ``str`` or ``None``; the points come from manual assessment
fill_blank         mapping blank name -> ``str | None``
matching           mapping left text -> chosen right text (or ``None``)
ordering           the item texts in the order the student arranged them
=================  ==========================================================

Points are never negative, never exceed the maximum and are not rounded.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .models import (
    Essay,
    FillBlank,
    Grading,
    Matching,
    MultipleChoice,
    Ordering,
    Question,
    ShortAnswer,
    SingleChoice,
    TrueFalse,
)


class InvalidAnswer(ValueError):
    """The answer does not fit the question (unknown id, wrong type, ...)."""


@dataclass(frozen=True)
class Score:
    points: float
    max_points: int
    # True for an answered essay that still waits for manual assessment.
    pending: bool = False


def _normalize(text: str, case_sensitive: bool) -> str:
    text = text.strip()
    return text if case_sensitive else text.casefold()


def _text_matches(answer: str | None, accepted: Iterable[str], case_sensitive: bool) -> bool:
    if answer is None:
        return False
    if not isinstance(answer, str):
        raise InvalidAnswer("a text answer must be a string")
    given = _normalize(answer, case_sensitive)
    return any(given == _normalize(a, case_sensitive) for a in accepted)


def _share(max_points: int, numerator: int, denominator: int) -> float:
    """``max_points * numerator / denominator`` with a single division."""
    return max_points * numerator / denominator


def _score_single(q: SingleChoice, answer: Any) -> float:
    if answer is None:
        return 0.0
    if answer not in {o.id for o in q.options}:
        raise InvalidAnswer("unknown option id")
    return float(q.points) if answer == q.correct else 0.0


def _score_multiple(q: MultipleChoice, answer: Any) -> float:
    if not answer:
        return 0.0
    if isinstance(answer, str):
        raise InvalidAnswer("a multiple_choice answer is a collection of option ids")
    chosen = set(answer)
    if not chosen <= {o.id for o in q.options}:
        raise InvalidAnswer("unknown option id")
    correct = set(q.correct)
    right, wrong = len(chosen & correct), len(chosen - correct)
    if q.scoring == "partial":
        return _share(q.points, max(0, right - wrong), len(correct))
    return float(q.points) if chosen == correct else 0.0


def _score_true_false(q: TrueFalse, answer: Any) -> float:
    if answer is None:
        return 0.0
    if not isinstance(answer, bool):
        raise InvalidAnswer("a true_false answer is a boolean")
    return float(q.points) if answer == q.correct else 0.0


def _score_blanks(q: FillBlank, answer: Any) -> float:
    if not answer:
        return 0.0
    if not isinstance(answer, Mapping):
        raise InvalidAnswer("a fill_blank answer maps blank names to text")
    if not set(answer) <= set(q.blanks):
        raise InvalidAnswer("unknown blank name")
    right = sum(
        _text_matches(answer.get(name), blank.correct, blank.case_sensitive)
        for name, blank in q.blanks.items()
    )
    if q.scoring == "partial":
        return _share(q.points, right, len(q.blanks))
    return float(q.points) if right == len(q.blanks) else 0.0


def _score_matching(q: Matching, answer: Any) -> float:
    if not answer:
        return 0.0
    if not isinstance(answer, Mapping):
        raise InvalidAnswer("a matching answer maps left texts to right texts")
    lefts = {p.left for p in q.pairs}
    rights = {p.right for p in q.pairs}
    if not set(answer) <= lefts or not {v for v in answer.values() if v is not None} <= rights:
        raise InvalidAnswer("unknown matching value")
    right = sum(answer.get(p.left) == p.right for p in q.pairs)
    if q.scoring == "partial":
        return _share(q.points, right, len(q.pairs))
    return float(q.points) if right == len(q.pairs) else 0.0


def _score_ordering(q: Ordering, answer: Any) -> float:
    if answer is None or (not isinstance(answer, str) and len(answer) == 0):
        return 0.0
    if isinstance(answer, str) or not isinstance(answer, Sequence):
        raise InvalidAnswer("an ordering answer is a sequence of item texts")
    if sorted(answer) != sorted(q.items):
        raise InvalidAnswer("an ordering answer must contain every item exactly once")
    right = sum(a == c for a, c in zip(answer, q.items, strict=True))
    if q.scoring == "partial":
        return _share(q.points, right, len(q.items))
    return float(q.points) if right == len(q.items) else 0.0


def score_question(q: Question, answer: Any, manual_points: float | None = None) -> Score:
    """Score one answer. ``manual_points`` is only used for essay questions."""
    if manual_points is not None and not isinstance(q, Essay):
        raise InvalidAnswer("manual points only apply to essay questions")

    if isinstance(q, Essay):
        if answer is None or (isinstance(answer, str) and not answer.strip()):
            return Score(0.0, q.points)  # nothing to assess
        if manual_points is None:
            return Score(0.0, q.points, pending=True)
        if not 0 <= manual_points <= q.points:
            raise InvalidAnswer(f"manual points must be between 0 and {q.points}")
        return Score(float(manual_points), q.points)

    if isinstance(q, SingleChoice):
        points = _score_single(q, answer)
    elif isinstance(q, MultipleChoice):
        points = _score_multiple(q, answer)
    elif isinstance(q, TrueFalse):
        points = _score_true_false(q, answer)
    elif isinstance(q, ShortAnswer):
        points = float(q.points) if _text_matches(answer, q.correct, q.case_sensitive) else 0.0
    elif isinstance(q, FillBlank):
        points = _score_blanks(q, answer)
    elif isinstance(q, Matching):
        points = _score_matching(q, answer)
    else:
        assert isinstance(q, Ordering)
        points = _score_ordering(q, answer)
    return Score(points, q.points)


# --- Whole exams ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExamScore:
    points: float
    max_points: int
    percentage: float
    pending: list[str] = field(default_factory=list)  # essay IDs awaiting assessment
    grade: str | None = None  # None while manual assessment is pending or no grading is set


def grade_for(percentage: float, grading: Grading) -> str:
    """The grade whose threshold is the highest one not above ``percentage``."""
    ordered = sorted(grading.thresholds.items(), key=lambda kv: kv[1])
    grade = ordered[0][0]
    for name, limit in ordered:
        if limit <= percentage:
            grade = name
    return grade


def score_exam(
    questions: Sequence[Question],
    answers: Mapping[str, Any],
    manual_points: Mapping[str, float] | None = None,
    grading: Grading | None = None,
) -> ExamScore:
    """Sum the scores of all questions. Missing answers count as unanswered."""
    manual = manual_points or {}
    ids = {q.id for q in questions}
    if not (set(answers) | set(manual)) <= ids:
        raise InvalidAnswer("answers refer to a question that is not in the exam")
    total = 0.0
    maximum = 0
    pending: list[str] = []
    for q in questions:
        s = score_question(q, answers.get(q.id), manual.get(q.id))
        total += s.points
        maximum += s.max_points
        if s.pending:
            pending.append(q.id)
    percentage = total / maximum * 100 if maximum else 0.0
    grade = None
    if grading is not None and not pending:
        grade = grade_for(percentage, grading)
    return ExamScore(total, maximum, percentage, pending, grade)
