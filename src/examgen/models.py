"""Typed models for question banks and exams (structure only).

These models enforce shape: required fields, data types, known keys and simple
bounds. Rules that span fields or documents (answer references, blank
placeholders, point sums, unique IDs, selection feasibility) live in
:mod:`examgen.validator`. See ``doc/FORMAT.md``.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ID_PATTERN = r"^[A-Za-z][A-Za-z0-9_-]*$"
NAME_PATTERN = r"^[A-Za-z][A-Za-z0-9_]*$"

Id = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
BlankName = Annotated[str, StringConstraints(pattern=NAME_PATTERN)]
# Text that must contain at least one non-whitespace character.
Text = Annotated[str, StringConstraints(pattern=r"\S")]
Language = Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")]
Points = Annotated[int, Field(gt=0)]

QuestionType = Literal[
    "single_choice",
    "multiple_choice",
    "true_false",
    "short_answer",
    "essay",
    "fill_blank",
    "matching",
    "ordering",
]
Difficulty = Literal["basic", "intermediate", "advanced"]
Bloom = Literal["remember", "understand", "apply", "analyze", "evaluate", "create"]
Scoring = Literal["all_or_nothing", "partial"]


class _Strict(BaseModel):
    """Unknown keys are rejected and no type coercion happens ("53" is not 53)."""

    model_config = ConfigDict(extra="forbid", strict=True)


# --- Questions ---------------------------------------------------------------------------------


class Option(_Strict):
    id: Id
    text: Text


class _QuestionBase(_Strict):
    id: Id
    points: Points
    question: Text
    category: Text | None = None
    difficulty: Difficulty | None = None
    bloom: Bloom | None = None
    learning_outcomes: list[Text] | None = None
    tags: list[Text] | None = None
    estimated_time: Points | None = None
    explanation: Text | None = None


class SingleChoice(_QuestionBase):
    type: Literal["single_choice"]
    options: list[Option] = Field(min_length=2)
    correct: Id


class MultipleChoice(_QuestionBase):
    type: Literal["multiple_choice"]
    scoring: Scoring = "all_or_nothing"
    options: list[Option] = Field(min_length=3)
    correct: list[Id] = Field(min_length=2)


class TrueFalse(_QuestionBase):
    type: Literal["true_false"]
    correct: bool


class ShortAnswer(_QuestionBase):
    type: Literal["short_answer"]
    correct: list[Text] = Field(min_length=1)
    case_sensitive: bool = True


class Criterion(_Strict):
    description: Text
    points: Points


class Assessment(_Strict):
    method: Literal["manual"]
    criteria: list[Criterion] = Field(min_length=1)
    model_answer: Text | None = None


class Essay(_QuestionBase):
    type: Literal["essay"]
    assessment: Assessment


class Blank(_Strict):
    correct: list[Text] = Field(min_length=1)
    case_sensitive: bool = True


class FillBlank(_QuestionBase):
    type: Literal["fill_blank"]
    scoring: Scoring = "partial"
    blanks: dict[BlankName, Blank] = Field(min_length=1)


class Pair(_Strict):
    left: Text
    right: Text


class Matching(_QuestionBase):
    type: Literal["matching"]
    scoring: Scoring = "partial"
    pairs: list[Pair] = Field(min_length=2)


class Ordering(_QuestionBase):
    type: Literal["ordering"]
    scoring: Scoring = "all_or_nothing"
    items: list[Text] = Field(min_length=2)


Question = Annotated[
    SingleChoice
    | MultipleChoice
    | TrueFalse
    | ShortAnswer
    | Essay
    | FillBlank
    | Matching
    | Ordering,
    Field(discriminator="type"),
]

# --- Documents ---------------------------------------------------------------------------------


class BankMeta(_Strict):
    id: Id
    title: Text
    language: Language
    version: Text | None = None
    author: Text | None = None
    organization: Text | None = None
    description: Text | None = None


class QuestionBank(_Strict):
    schema_version: Literal[1]
    bank: BankMeta
    questions: list[Question] = Field(min_length=1)


class ExamMeta(_Strict):
    id: Id
    title: Text
    language: Language
    version: Text | None = None
    author: Text | None = None
    organization: Text | None = None
    description: Text | None = None


class Settings(_Strict):
    duration: Annotated[int, Field(ge=0)] = 0
    attempts: Points = 1
    shuffle_questions: bool = False
    shuffle_answers: bool = True
    seed: int | None = None


class Grading(_Strict):
    type: Literal["percentage"]
    thresholds: dict[Text, Annotated[int, Field(ge=0, le=100)]] = Field(min_length=1)


class SelectionRule(_Strict):
    count: Points
    category: Text | None = None
    type: QuestionType | None = None
    exclude_types: list[QuestionType] | None = Field(default=None, min_length=1)
    difficulty: Difficulty | None = None
    bloom: Bloom | None = None
    tags: list[Text] | None = Field(default=None, min_length=1)
    learning_outcomes: list[Text] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _needs_a_filter(self) -> SelectionRule:
        filters = (
            "category",
            "type",
            "exclude_types",
            "difficulty",
            "bloom",
            "tags",
            "learning_outcomes",
        )
        if all(getattr(self, name) is None for name in filters):
            raise ValueError("a selection rule needs at least one filter")
        return self


class Exam(_Strict):
    schema_version: Literal[1]
    exam: ExamMeta
    settings: Settings | None = None
    grading: Grading | None = None
    questions: list[Question] | None = Field(default=None, min_length=1)
    banks: list[Text] | None = Field(default=None, min_length=1)
    selection: list[SelectionRule] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _one_form(self) -> Exam:
        standalone = self.questions is not None
        from_banks = self.banks is not None or self.selection is not None
        if standalone and from_banks:
            raise ValueError("an exam has either 'questions' or 'banks' + 'selection', not both")
        if not standalone and not from_banks:
            raise ValueError("an exam needs either 'questions' or 'banks' + 'selection'")
        if from_banks and (self.banks is None or self.selection is None):
            raise ValueError("'banks' and 'selection' must be given together")
        return self


Document = QuestionBank | Exam
