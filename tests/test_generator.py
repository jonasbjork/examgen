import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from examgen import generator
from examgen.generator import (
    GenerationError,
    ManifestError,
    SelectionError,
    generate_variant,
    latest_manifest,
    read_manifest,
    restore_variant,
    write_manifest,
)
from examgen.validator import validate_file


def make_bank(path: Path, prefix: str, n: int, category: str, qtype: str = "single_choice") -> None:
    questions: list[dict[str, Any]] = []
    for i in range(n):
        base = {
            "id": f"{prefix}-{i:03d}",
            "points": 1 + i % 3,
            "category": category,
            "question": "Q?",
        }
        if qtype == "single_choice":
            base |= {
                "type": "single_choice",
                "options": [{"id": c, "text": c.upper()} for c in "abcd"],
                "correct": "b",
            }
        elif qtype == "ordering":
            base |= {"type": "ordering", "items": ["ett", "två", "tre", "fyra"]}
        elif qtype == "matching":
            base |= {
                "type": "matching",
                "pairs": [{"left": f"l{k}", "right": f"r{k}"} for k in range(4)],
            }
        else:
            base |= {"type": "true_false", "correct": True}
        questions.append(base)
    doc = {
        "schema_version": 1,
        "bank": {"id": f"bank-{prefix.lower()}", "title": prefix, "language": "sv-SE"},
        "questions": questions,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")


def make_exam(
    path: Path, selection: list[dict[str, Any]], banks: list[str], **settings: Any
) -> None:
    doc = {
        "schema_version": 1,
        "exam": {"id": "ex", "title": "Ex", "language": "sv-SE", "version": "1.0.0"},
        "banks": banks,
        "selection": selection,
        "settings": settings,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    make_bank(tmp_path / "banks/a.yaml", "A", 20, "net")
    make_bank(tmp_path / "banks/b.yaml", "B", 10, "sec", "true_false")
    make_bank(tmp_path / "banks/c.yaml", "C", 6, "ops", "ordering")
    make_bank(tmp_path / "banks/d.yaml", "D", 6, "cmd", "matching")
    make_exam(
        tmp_path / "exams/e.yaml",
        [
            {"category": "net", "count": 8},
            {"category": "sec", "count": 4},
            {"type": "ordering", "count": 2},
            {"type": "matching", "count": 2},
        ],
        ["../banks/a.yaml", "../banks/b.yaml", "../banks/c.yaml", "../banks/d.yaml"],
        seed=7,
        shuffle_questions=True,
    )
    return tmp_path


def variant(project: Path, seed: int | None = None):
    result = validate_file(project / "exams/e.yaml", root=project)
    assert result.ok, [str(i) for i in result.issues]
    return result, generate_variant(result, seed)


def ids(v) -> list[str]:
    return [q.id for q in v.questions]


def test_exact_count_and_no_duplicates(project: Path) -> None:
    _, v = variant(project)
    assert len(v.items) == 16
    assert len(set(ids(v))) == 16


def test_same_seed_same_result(project: Path) -> None:
    _, v1 = variant(project)
    _, v2 = variant(project)
    assert v1.manifest == v2.manifest
    assert ids(v1) == ids(v2)


def test_different_seed_differs_and_cli_seed_overrides_settings(project: Path) -> None:
    _, base = variant(project)
    _, other = variant(project, seed=8)
    assert other.manifest.seed == 8
    assert other.manifest.artifact_id != base.manifest.artifact_id
    assert ids(other) != ids(base)


def test_selection_order_without_shuffle_is_by_rule_then_id(tmp_path: Path) -> None:
    make_bank(tmp_path / "banks/a.yaml", "A", 20, "net")
    make_bank(tmp_path / "banks/b.yaml", "B", 10, "sec", "true_false")
    make_exam(
        tmp_path / "e.yaml",
        [{"category": "sec", "count": 3}, {"category": "net", "count": 3}],
        ["banks/a.yaml", "banks/b.yaml"],
        seed=1,
    )
    result = validate_file(tmp_path / "e.yaml", root=tmp_path)
    got = ids(generate_variant(result))
    assert [i[0] for i in got] == ["B", "B", "B", "A", "A", "A"]
    assert got[:3] == sorted(got[:3]) and got[3:] == sorted(got[3:])


def test_overlapping_rules_do_not_pick_the_same_question(tmp_path: Path) -> None:
    make_bank(tmp_path / "banks/a.yaml", "A", 6, "net")
    make_exam(
        tmp_path / "e.yaml",
        [{"category": "net", "count": 3}, {"type": "single_choice", "count": 3}],
        ["banks/a.yaml"],
        seed=3,
    )
    result = validate_file(tmp_path / "e.yaml", root=tmp_path)
    for seed in range(50):
        assert len(set(ids(generate_variant(result, seed)))) == 6


def test_top_down_selection_can_fail_for_some_seeds_with_an_exact_message(tmp_path: Path) -> None:
    # Rule 0 may take X, which rule 1 needs. 'validate' cannot know, the generator reports it.
    def sc(qid: str, category: str) -> dict[str, Any]:
        return {
            "id": qid, "type": "single_choice", "points": 1, "category": category,
            "question": "Q?", "options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}],
            "correct": "a",
        }  # fmt: skip

    doc = {
        "schema_version": 1,
        "bank": {"id": "b", "title": "B", "language": "sv"},
        "questions": [sc("X", "net"), sc("Y", "misc")],
    }
    (tmp_path / "a.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    make_exam(
        tmp_path / "e.yaml",
        [{"type": "single_choice", "count": 1}, {"category": "net", "count": 1}],
        ["a.yaml"],
    )
    result = validate_file(tmp_path / "e.yaml", root=tmp_path)
    assert result.ok
    outcomes = []
    for seed in range(40):
        try:
            outcomes.append(sorted(ids(generate_variant(result, seed))))
        except SelectionError as exc:
            assert "selection[1] (category=net): asks for 1 questions, only 0 available" in str(exc)
            outcomes.append("failed")
    assert "failed" in outcomes
    assert ["X", "Y"] in outcomes


def test_seed_is_required(project: Path) -> None:
    make_exam(
        project / "exams/noseed.yaml",
        [{"category": "net", "count": 2}],
        ["../banks/a.yaml"],
    )
    result = validate_file(project / "exams/noseed.yaml", root=project)
    with pytest.raises(GenerationError, match="seed is required"):
        generate_variant(result)
    assert generate_variant(result, seed=1).manifest.seed == 1


def test_option_order_is_a_permutation_and_always_in_manifest(project: Path) -> None:
    _, v = variant(project)
    for item in v.items:
        q = item.question
        if q.type == "single_choice":
            assert sorted(item.order) == ["a", "b", "c", "d"]
        elif q.type == "ordering":
            assert sorted(item.order) == sorted(q.items)
            assert list(item.order) != q.items  # never shown in the correct order
        elif q.type == "matching":
            assert sorted(item.order) == sorted(p.right for p in q.pairs)
            assert list(item.order) != [p.right for p in q.pairs]
        else:
            assert item.order is None


def test_shuffle_answers_false_keeps_choice_order(tmp_path: Path) -> None:
    make_bank(tmp_path / "banks/a.yaml", "A", 5, "net")
    make_exam(
        tmp_path / "e.yaml",
        [{"category": "net", "count": 5}],
        ["banks/a.yaml"],
        seed=1,
        shuffle_answers=False,
    )
    v = generate_variant(validate_file(tmp_path / "e.yaml", root=tmp_path))
    assert all(list(i.order) == ["a", "b", "c", "d"] for i in v.items)


def test_standalone_exam_keeps_yaml_order_unless_shuffled(fixtures: Path) -> None:
    result = validate_file(fixtures / "exams" / "standalone.yaml")
    v = generate_variant(result, seed=1)
    assert ids(v) == ["X-001"]
    assert all(i.bank is None for i in v.items)


def test_totals(project: Path) -> None:
    _, v = variant(project)
    assert v.total_points == sum(q.points for q in v.questions)
    assert v.estimated_seconds == (0, 0)


# --- Manifest ----------------------------------------------------------------------------------


def test_manifest_roundtrip_restores_identical_variant(project: Path, tmp_path: Path) -> None:
    result, v = variant(project)
    path = write_manifest(tmp_path / "out", v.manifest)
    assert path.name == f"{v.manifest.artifact_id}.manifest.json"
    restored = restore_variant(result, read_manifest(path))
    assert ids(restored) == ids(v)
    assert [i.order for i in restored.items] == [i.order for i in v.items]


def test_manifest_contains_no_answers(project: Path, tmp_path: Path) -> None:
    _, v = variant(project)
    text = write_manifest(tmp_path, v.manifest).read_text(encoding="utf-8")
    assert "correct" not in text
    assert set(json.loads(text)) == {
        "manifest_version", "generator_version", "artifact_id", "exam_id",
        "exam_version", "seed", "input_hash", "questions",
    }  # fmt: skip


def test_manifest_is_stale_when_a_bank_changes(project: Path) -> None:
    result, v = variant(project)
    bank = project / "banks/a.yaml"
    bank.write_text(bank.read_text(encoding="utf-8").replace("points: 1", "points: 2", 1))
    changed = validate_file(project / "exams/e.yaml", root=project)
    with pytest.raises(ManifestError, match="have changed"):
        restore_variant(changed, v.manifest)


def test_comment_or_layout_changes_do_not_invalidate_manifest(project: Path) -> None:
    result, v = variant(project)
    exam = project / "exams/e.yaml"
    exam.write_text("# kommentar\n" + exam.read_text(encoding="utf-8"), encoding="utf-8")
    again = validate_file(exam, root=project)
    assert restore_variant(again, v.manifest).manifest == v.manifest


def test_manifest_for_other_generator_version_or_exam_is_rejected(project: Path) -> None:
    result, v = variant(project)
    old = v.manifest.model_copy(update={"generator_version": "0.0.0"})
    with pytest.raises(ManifestError, match="run 'examgen generate' again"):
        restore_variant(result, old)
    foreign = v.manifest.model_copy(update={"exam_id": "other"})
    with pytest.raises(ManifestError, match="belongs to exam"):
        restore_variant(result, foreign)


def test_read_manifest_errors(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="not found"):
        read_manifest(tmp_path / "missing.manifest.json")
    bad = tmp_path / "bad.manifest.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ManifestError, match="unreadable"):
        read_manifest(bad)
    bad.write_text('{"manifest_version": 1}', encoding="utf-8")
    with pytest.raises(ManifestError, match="unreadable"):
        read_manifest(bad)


def test_latest_manifest(project: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    with pytest.raises(ManifestError, match="no manifest"):
        latest_manifest(out)
    out.mkdir()
    _, v1 = variant(project, seed=1)
    _, v2 = variant(project, seed=2)
    write_manifest(out, v1.manifest)
    p2 = write_manifest(out, v2.manifest)
    assert latest_manifest(out) == p2


def test_shuffle_is_stable_across_runs() -> None:
    """Pins the shuffle algorithm: a change here must come with a new generator version."""
    import random

    assert generator._shuffled(list(range(8)), random.Random(42)) == [6, 4, 3, 2, 7, 1, 0, 5]  # noqa: SLF001
