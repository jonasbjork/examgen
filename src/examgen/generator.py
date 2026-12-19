"""Exam variant generation and the private selection manifest.

A variant is fully determined by the exam definition, the question banks, the seed
and the generator version. The manifest records the result (which questions, in
which order, with which answer order) so that every export and the answer key are
built from the *same* variant without drawing new random numbers.

Randomness uses ``random.Random(seed).random()`` with a hand-written Fisher–Yates
shuffle. ``random.shuffle`` and ``random.sample`` are not guaranteed to be stable
between Python versions; the Mersenne Twister stream is. Changing the algorithm
requires a new ``__version__`` so that old manifests are detected as outdated.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from . import __version__
from .models import (
    Exam,
    Matching,
    MultipleChoice,
    Ordering,
    Question,
    QuestionBank,
    SelectionRule,
    SingleChoice,
)
from .validator import ValidationResult, rule_matches

MANIFEST_SUFFIX = ".manifest.json"


class GenerationError(Exception):
    """The exam could not be generated. The message is safe to show to users."""


class SelectionError(GenerationError):
    """A selection rule asks for more questions than are available."""


class ManifestError(GenerationError):
    """A manifest is missing, unreadable or does not match the current sources."""


# --- Manifest ----------------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class ManifestQuestion(_Strict):
    id: str
    bank: str | None
    # Presentation order: option ids (choice), right-hand texts (matching) or item
    # texts (ordering). ``None`` for questions without reorderable parts.
    order: list[str] | None


class Manifest(_Strict):
    manifest_version: Literal[1]
    generator_version: str
    artifact_id: str
    exam_id: str
    exam_version: str | None
    seed: int
    input_hash: str
    questions: list[ManifestQuestion]


@dataclass(frozen=True)
class SelectedQuestion:
    question: Question
    bank: str | None
    order: tuple[str, ...] | None


@dataclass(frozen=True)
class ExamVariant:
    exam: Exam
    items: tuple[SelectedQuestion, ...]
    manifest: Manifest

    @property
    def questions(self) -> list[Question]:
        return [i.question for i in self.items]

    @property
    def total_points(self) -> int:
        return sum(i.question.points for i in self.items)

    @property
    def estimated_seconds(self) -> tuple[int, int]:
        """``(total seconds, number of questions that have an estimate)``."""
        times = [i.question.estimated_time for i in self.items if i.question.estimated_time]
        return sum(times), len(times)


# --- Helpers -----------------------------------------------------------------------------------


def element_keys(q: Question) -> list[str] | None:
    """Stable identifiers of the reorderable parts of a question."""
    if isinstance(q, SingleChoice | MultipleChoice):
        return [o.id for o in q.options]
    if isinstance(q, Matching):
        return [p.right for p in q.pairs]
    if isinstance(q, Ordering):
        return list(q.items)
    return None


def _shuffled[T](items: Sequence[T], rng: random.Random) -> list[T]:
    out = list(items)
    for i in range(len(out) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        out[i], out[j] = out[j], out[i]
    return out


def _shuffled_differently[T](items: Sequence[T], rng: random.Random) -> list[T]:
    """Shuffle, retrying a bounded number of times to avoid the original order."""
    out = _shuffled(items, rng)
    for _ in range(50):
        if out != list(items) or len(items) < 2:
            break
        out = _shuffled(items, rng)
    return out


def _presentation_order(q: Question, shuffle_answers: bool, rng: random.Random) -> list[str] | None:
    keys = element_keys(q)
    if keys is None:
        return None
    if isinstance(q, SingleChoice | MultipleChoice):
        return _shuffled(keys, rng) if shuffle_answers else keys
    # Matching and ordering would reveal the answer in source order, so always shuffle.
    return _shuffled_differently(keys, rng)


def compute_input_hash(exam: Exam, banks: Sequence[QuestionBank]) -> str:
    """Hash of the parsed content (not the file bytes: comments and layout do not count)."""
    payload = {
        "exam": exam.model_dump(mode="json"),
        "banks": [b.model_dump(mode="json") for b in banks],
    }
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _artifact_id(exam_id: str, seed: int, input_hash: str) -> str:
    digest = hashlib.sha256(f"{__version__}|{seed}|{input_hash}".encode()).hexdigest()
    return f"{exam_id}-{digest[:8]}"


def _describe(rule: SelectionRule) -> str:
    fields = rule.model_dump(exclude={"count"}, exclude_none=True)
    return ", ".join(f"{k}={v}" for k, v in fields.items())


def _pool(result: ValidationResult) -> list[tuple[Question, str | None]]:
    """All candidate questions with their bank ID, stably sorted by question ID."""
    pairs = [(q, rb.bank.bank.id) for rb in result.banks for q in rb.bank.questions]
    return sorted(pairs, key=lambda p: p[0].id)


def _select(
    rules: Sequence[SelectionRule],
    pool: list[tuple[Question, str | None]],
    shuffle_questions: bool,
    rng: random.Random,
) -> list[tuple[Question, str | None]]:
    chosen: list[tuple[Question, str | None]] = []
    taken: set[str] = set()
    for i, rule in enumerate(rules):
        candidates = [p for p in pool if p[0].id not in taken and rule_matches(rule, p[0])]
        if len(candidates) < rule.count:
            raise SelectionError(
                f"selection[{i}] ({_describe(rule)}): asks for {rule.count} questions, "
                f"only {len(candidates)} available"
            )
        picked = _shuffled(candidates, rng)[: rule.count]
        if not shuffle_questions:
            picked.sort(key=lambda p: p[0].id)
        taken.update(p[0].id for p in picked)
        chosen.extend(picked)
    return chosen


# --- Public API --------------------------------------------------------------------------------


def generate_variant(result: ValidationResult, seed: int | None = None) -> ExamVariant:
    """Create a new variant. ``seed`` overrides ``settings.seed``."""
    exam = _exam_of(result)
    settings = exam.settings
    effective = seed if seed is not None else (settings.seed if settings else None)
    if effective is None:
        raise GenerationError(
            "a seed is required: set settings.seed in the exam or pass --seed "
            "(everything in output/ must be reproducible from the sources)"
        )
    shuffle_questions = bool(settings and settings.shuffle_questions)
    shuffle_answers = settings.shuffle_answers if settings else True
    rng = random.Random(effective)

    if exam.questions is not None:
        chosen: list[tuple[Question, str | None]] = [(q, None) for q in exam.questions]
        if shuffle_questions:
            chosen = _shuffled(chosen, rng)
    else:
        assert exam.selection is not None
        chosen = _select(exam.selection, _pool(result), shuffle_questions, rng)
        if shuffle_questions:
            chosen = _shuffled(chosen, rng)

    items = tuple(
        SelectedQuestion(
            q,
            bank,
            tuple(order) if (order := _presentation_order(q, shuffle_answers, rng)) else None,
        )
        for q, bank in chosen
    )
    input_hash = compute_input_hash(exam, [rb.bank for rb in result.banks])
    manifest = Manifest(
        manifest_version=1,
        generator_version=__version__,
        artifact_id=_artifact_id(exam.exam.id, effective, input_hash),
        exam_id=exam.exam.id,
        exam_version=exam.exam.version,
        seed=effective,
        input_hash=input_hash,
        questions=[
            ManifestQuestion(
                id=i.question.id, bank=i.bank, order=list(i.order) if i.order else None
            )
            for i in items
        ],
    )
    return ExamVariant(exam, items, manifest)


def _exam_of(result: ValidationResult) -> Exam:
    if not result.ok or not isinstance(result.document, Exam):
        raise GenerationError(
            f"{result.file}: not a valid exam definition (run 'examgen validate')"
        )
    return result.document


def restore_variant(result: ValidationResult, manifest: Manifest) -> ExamVariant:
    """Rebuild a variant from a manifest, refusing outdated or foreign manifests."""
    exam = _exam_of(result)
    if manifest.generator_version != __version__:
        raise ManifestError(
            f"manifest was made by examgen {manifest.generator_version}, this is {__version__}; "
            "run 'examgen generate' again"
        )
    if manifest.exam_id != exam.exam.id:
        raise ManifestError(f"manifest belongs to exam {manifest.exam_id!r}, not {exam.exam.id!r}")
    if manifest.input_hash != compute_input_hash(exam, [rb.bank for rb in result.banks]):
        raise ManifestError(
            "the exam or its question banks have changed since the manifest was made; "
            "run 'examgen generate' again"
        )

    if exam.questions is not None:
        by_id: dict[str, tuple[Question, str | None]] = {q.id: (q, None) for q in exam.questions}
    else:
        by_id = {q.id: (q, bank) for q, bank in _pool(result)}

    items: list[SelectedQuestion] = []
    for mq in manifest.questions:
        if mq.id not in by_id:
            raise ManifestError(f"manifest refers to unknown question {mq.id!r}")
        q, bank = by_id[mq.id]
        keys = element_keys(q)
        if (keys is None) != (mq.order is None) or (
            keys is not None and mq.order is not None and sorted(keys) != sorted(mq.order)
        ):
            raise ManifestError(f"manifest order for question {mq.id!r} does not match the source")
        items.append(SelectedQuestion(q, bank, tuple(mq.order) if mq.order else None))
    return ExamVariant(exam, tuple(items), manifest)


def manifest_path(directory: Path, manifest: Manifest) -> Path:
    return directory / f"{manifest.artifact_id}{MANIFEST_SUFFIX}"


def write_manifest(directory: Path, manifest: Manifest) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = manifest_path(directory, manifest)
    path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def read_manifest(path: Path) -> Manifest:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Manifest.model_validate(raw)
    except FileNotFoundError:
        raise ManifestError(f"{path}: manifest not found; run 'examgen generate'") from None
    except (OSError, ValueError, ValidationError) as exc:
        raise ManifestError(f"{path}: unreadable manifest ({type(exc).__name__})") from exc


def latest_manifest(directory: Path) -> Path:
    """The most recently written manifest in ``directory``."""
    found = sorted(directory.glob(f"*{MANIFEST_SUFFIX}"), key=lambda p: (p.stat().st_mtime, p.name))
    if not found:
        raise ManifestError(f"no manifest in {directory}; run 'examgen generate' first")
    return found[-1]
