from typing import Any

import pytest

from examgen.models import Grading, QuestionBank
from examgen.scoring import InvalidAnswer, grade_for, score_exam, score_question


def q(**kw: Any):
    """Build one question through the real model."""
    base = {"points": 4, "question": "Q?"}
    data = {
        "schema_version": 1,
        "bank": {"id": "b", "title": "B", "language": "sv"},
        "questions": [{"id": "Q-1", **base, **kw}],
    }
    return QuestionBank.model_validate(data).questions[0]


OPTS = [{"id": c, "text": c.upper()} for c in "abcde"]


def sc(**kw: Any):
    return q(type="single_choice", options=OPTS[:3], correct="b", **kw)


def mc(scoring: str, correct=("a", "b", "c")):
    return q(type="multiple_choice", options=OPTS, correct=list(correct), scoring=scoring)


def test_single_choice() -> None:
    assert score_question(sc(), "b").points == 4
    assert score_question(sc(), "a").points == 0
    assert score_question(sc(), None).points == 0
    with pytest.raises(InvalidAnswer):
        score_question(sc(), "z")


def test_multiple_choice_all_or_nothing() -> None:
    m = mc("all_or_nothing")
    assert score_question(m, {"a", "b", "c"}).points == 4
    assert score_question(m, ["a", "b"]).points == 0
    assert score_question(m, ["a", "b", "c", "d"]).points == 0
    assert score_question(m, []).points == 0
    assert score_question(m, None).points == 0


def test_multiple_choice_partial_formula() -> None:
    m = mc("partial")  # 3 correct, 4 points
    assert score_question(m, ["a"]).points == pytest.approx(4 / 3)
    assert score_question(m, ["a", "b"]).points == pytest.approx(8 / 3)
    assert score_question(m, ["a", "b", "c"]).points == 4
    # (2 right - 1 wrong) / 3
    assert score_question(m, ["a", "b", "d"]).points == pytest.approx(4 / 3)
    # never negative
    assert score_question(m, ["d", "e"]).points == 0
    assert score_question(m, ["a", "d", "e"]).points == 0


def test_multiple_choice_rejects_bad_input() -> None:
    with pytest.raises(InvalidAnswer):
        score_question(mc("partial"), ["z"])
    with pytest.raises(InvalidAnswer):
        score_question(mc("partial"), "abc")


def test_true_false() -> None:
    t = q(type="true_false", correct=True)
    assert score_question(t, True).points == 4
    assert score_question(t, False).points == 0
    assert score_question(t, None).points == 0
    with pytest.raises(InvalidAnswer):
        score_question(t, "true")


def test_short_answer_normalization() -> None:
    s = q(type="short_answer", correct=["mkdir", "mkdir -p"])
    assert score_question(s, "  mkdir ").points == 4
    assert score_question(s, "mkdir -p").points == 4
    assert score_question(s, "MKDIR").points == 0  # case sensitive by default
    assert score_question(s, "mk dir").points == 0
    assert score_question(s, None).points == 0
    ci = q(type="short_answer", correct=["Stockholm"], case_sensitive=False)
    assert score_question(ci, "  sTOCKHOLM").points == 4


def test_short_answer_inner_whitespace_is_kept() -> None:
    s = q(type="short_answer", correct=["ls -l"])
    assert score_question(s, "ls  -l").points == 0


def fb(scoring: str):
    return q(
        type="fill_blank",
        question="{{a}} {{b}} {{c}} {{d}}",
        scoring=scoring,
        blanks={
            "a": {"correct": ["1"]},
            "b": {"correct": ["2", "two"]},
            "c": {"correct": ["X"], "case_sensitive": False},
            "d": {"correct": ["4"]},
        },
    )


def test_fill_blank_partial_and_strict() -> None:
    p, s = fb("partial"), fb("all_or_nothing")
    allright = {"a": "1", "b": "two", "c": " x ", "d": "4"}
    assert score_question(p, allright).points == 4
    assert score_question(s, allright).points == 4
    one_wrong = {**allright, "d": "5"}
    assert score_question(p, one_wrong).points == 3
    assert score_question(s, one_wrong).points == 0
    assert score_question(p, {"a": "1"}).points == 1
    assert score_question(p, None).points == 0
    with pytest.raises(InvalidAnswer):
        score_question(p, {"nope": "1"})


def match(scoring: str):
    return q(
        type="matching",
        scoring=scoring,
        pairs=[{"left": f"l{i}", "right": f"r{i}"} for i in range(4)],
    )


def test_matching() -> None:
    perfect = {f"l{i}": f"r{i}" for i in range(4)}
    swapped = {**perfect, "l0": "r1", "l1": "r0"}
    assert score_question(match("partial"), perfect).points == 4
    assert score_question(match("partial"), swapped).points == 2
    assert score_question(match("all_or_nothing"), swapped).points == 0
    assert score_question(match("all_or_nothing"), perfect).points == 4
    assert score_question(match("partial"), {"l0": "r0"}).points == 1
    assert score_question(match("partial"), {}).points == 0
    with pytest.raises(InvalidAnswer):
        score_question(match("partial"), {"l0": "nope"})


def order(scoring: str):
    return q(type="ordering", scoring=scoring, items=["a", "b", "c", "d"])


def test_ordering() -> None:
    assert score_question(order("all_or_nothing"), ["a", "b", "c", "d"]).points == 4
    assert score_question(order("all_or_nothing"), ["b", "a", "c", "d"]).points == 0
    assert score_question(order("partial"), ["b", "a", "c", "d"]).points == 2
    assert score_question(order("partial"), ["d", "c", "b", "a"]).points == 0
    assert score_question(order("partial"), None).points == 0
    with pytest.raises(InvalidAnswer):
        score_question(order("partial"), ["a", "b"])


ESSAY = {
    "type": "essay",
    "assessment": {"method": "manual", "criteria": [{"description": "k", "points": 4}]},
}


def test_essay_manual_assessment() -> None:
    e = q(**ESSAY)
    pending = score_question(e, "Mitt svar")
    assert pending.pending and pending.points == 0
    done = score_question(e, "Mitt svar", manual_points=3.5)
    assert not done.pending and done.points == 3.5
    with pytest.raises(InvalidAnswer):
        score_question(e, "Mitt svar", manual_points=5)
    with pytest.raises(InvalidAnswer):
        score_question(e, "Mitt svar", manual_points=-1)


def test_unanswered_essay_scores_zero_without_waiting_for_assessment() -> None:
    e = q(**ESSAY)
    for blank in (None, "", "   \n"):
        s = score_question(e, blank)
        assert s.points == 0 and not s.pending


def test_manual_points_on_non_essay_rejected() -> None:
    with pytest.raises(InvalidAnswer):
        score_question(sc(), "b", manual_points=1)


GRADING = Grading.model_validate({"type": "percentage", "thresholds": {"IG": 0, "G": 60, "VG": 85}})


@pytest.mark.parametrize(
    ("pct", "grade"),
    [(0, "IG"), (59.999, "IG"), (60, "G"), (84.99, "G"), (85, "VG"), (100, "VG")],
)
def test_grade_boundaries(pct: float, grade: str) -> None:
    assert grade_for(pct, GRADING) == grade


def distinct(*specs: dict[str, Any]):
    data = {
        "schema_version": 1,
        "bank": {"id": "b", "title": "B", "language": "sv"},
        "questions": [
            {"id": f"Q-{i}", "points": 2, "question": "Q?", **s} for i, s in enumerate(specs, 1)
        ],
    }
    return QuestionBank.model_validate(data).questions


def test_exam_totals_and_grade() -> None:
    qs = distinct(
        {"type": "true_false", "correct": True},
        {"type": "true_false", "correct": False},
        {"type": "true_false", "correct": True},
        {"type": "true_false", "correct": True},
        {"type": "true_false", "correct": True},
    )
    answers = {"Q-1": True, "Q-2": False, "Q-3": True, "Q-4": False}  # Q-5 unanswered
    result = score_exam(qs, answers, grading=GRADING)
    assert (result.points, result.max_points) == (6, 10)
    assert result.percentage == 60
    assert result.grade == "G"
    assert result.pending == []


def test_exam_with_pending_essay_has_no_final_grade() -> None:
    qs = distinct(
        {"type": "true_false", "correct": True},
        {
            "type": "essay",
            "assessment": {"method": "manual", "criteria": [{"description": "k", "points": 2}]},
        },
    )
    result = score_exam(qs, {"Q-1": True, "Q-2": "svar"}, grading=GRADING)
    assert result.pending == ["Q-2"]
    assert result.grade is None
    graded = score_exam(qs, {"Q-1": True, "Q-2": "svar"}, {"Q-2": 2}, grading=GRADING)
    assert graded.pending == [] and graded.grade == "VG"


def test_exam_rejects_answers_for_unknown_questions() -> None:
    qs = distinct({"type": "true_false", "correct": True})
    with pytest.raises(InvalidAnswer):
        score_exam(qs, {"Q-9": True})


def test_no_grading_means_no_grade() -> None:
    qs = distinct({"type": "true_false", "correct": True})
    assert score_exam(qs, {"Q-1": True}).grade is None
