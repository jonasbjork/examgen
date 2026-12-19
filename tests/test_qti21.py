import io
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from examgen.cli import app
from examgen.exporters import ExportError
from examgen.exporters.qti21 import CP_NS, QTI_NS, export_qti21, zip_bytes
from examgen.generator import ExamVariant, generate_variant
from examgen.validator import validate_file

ROOT = Path(__file__).resolve().parents[1]
COMPAT = ROOT / "compat" / "itslearning" / "exam.yaml"
runner = CliRunner()


def t(tag: str) -> str:
    return f"{{{QTI_NS}}}{tag}"


def compat_variant(seed: int | None = None) -> ExamVariant:
    result = validate_file(COMPAT)
    assert result.ok, [str(i) for i in result.issues]
    return generate_variant(result, seed)


def parse(files: dict[str, bytes], name: str) -> ET.Element:
    return ET.fromstring(files[name])


def single_variant(
    tmp_path: Path, question: dict[str, Any], language: str = "sv-SE"
) -> ExamVariant:
    doc = {
        "schema_version": 1,
        "exam": {"id": "e", "title": "E", "language": language},
        "questions": [{"id": "Q-1", "points": 2, "question": "Fråga?", **question}],
    }
    path = tmp_path / "exam.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    result = validate_file(path, root=tmp_path)
    assert result.ok, [str(i) for i in result.issues]
    return generate_variant(result, seed=1)


def item(files: dict[str, bytes], qid: str) -> ET.Element:
    return parse(files, f"items/{qid}.xml")


# --- Package structure ---------------------------------------------------------------------


def test_package_files_and_references_are_consistent() -> None:
    variant = compat_variant()
    files = export_qti21(variant).files
    ids = [i.question.id for i in variant.items]
    assert set(files) == {"imsmanifest.xml", "assessment.xml", *(f"items/{i}.xml" for i in ids)}

    manifest = parse(files, "imsmanifest.xml")
    resources = {r.get("identifier"): r for r in manifest.iter(f"{{{CP_NS}}}resource")}
    for res in resources.values():
        for f in res.iter(f"{{{CP_NS}}}file"):
            assert f.get("href") in files
        for dep in res.iter(f"{{{CP_NS}}}dependency"):
            assert dep.get("identifierref") in resources
    test_res = [r for r in resources.values() if r.get("type") == "imsqti_test_xmlv2p1"]
    assert len(test_res) == 1 and test_res[0].get("href") == "assessment.xml"

    assessment = parse(files, "assessment.xml")
    refs = [r.get("identifier") for r in assessment.iter(t("assessmentItemRef"))]
    assert refs == ids  # variant order
    for r in assessment.iter(t("assessmentItemRef")):
        assert r.get("href") in files


def test_all_documents_are_wellformed_and_in_the_qti_namespace() -> None:
    files = export_qti21(compat_variant()).files
    for name, data in files.items():
        root = ET.fromstring(data)
        assert root.tag.startswith(f"{{{CP_NS}}}" if name == "imsmanifest.xml" else f"{{{QTI_NS}}}")
        assert data.startswith(b"<?xml")


def test_zip_is_deterministic_and_manifest_comes_first() -> None:
    files = export_qti21(compat_variant()).files
    a, b = zip_bytes(files), zip_bytes(dict(reversed(files.items())))
    assert a == b
    with zipfile.ZipFile(io.BytesIO(a)) as z:
        assert z.testzip() is None
        assert z.namelist()[0] == "imsmanifest.xml"
        assert all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in z.infolist())


@pytest.mark.parametrize(
    "name", ["/abs.xml", "../x.xml", "a/../../x.xml", "a\\b.xml", "c:x.xml", ""]
)
def test_unsafe_zip_member_names_rejected(name: str) -> None:
    with pytest.raises(ExportError, match="unsafe"):
        zip_bytes({name: b"x"})


def test_same_variant_gives_identical_package() -> None:
    assert export_qti21(compat_variant()).files == export_qti21(compat_variant()).files


# --- Items -----------------------------------------------------------------------------------


def test_choice_order_follows_the_manifest_and_is_not_shuffled_by_the_platform() -> None:
    variant = compat_variant()
    files = export_qti21(variant).files
    for sel in variant.items:
        if sel.question.type != "single_choice":
            continue
        root = item(files, sel.question.id)
        inter = root.find(f".//{t('choiceInteraction')}")
        assert inter is not None and inter.get("shuffle") == "false"
        assert inter.get("maxChoices") == "1"
        assert [c.get("identifier") for c in inter] == list(sel.order or ())


def test_single_choice_correct_response_uses_option_id_not_position() -> None:
    files = export_qti21(compat_variant()).files
    root = item(files, "KOMPAT-001")
    correct = root.find(f"{t('responseDeclaration')}/{t('correctResponse')}/{t('value')}")
    assert correct is not None and correct.text == "b"
    texts = {c.get("identifier"): "".join(c.itertext()) for c in root.iter(t("simpleChoice"))}
    assert texts["b"] == "5"


def test_multiple_choice() -> None:
    root = item(export_qti21(compat_variant()).files, "KOMPAT-003")
    decl = root.find(t("responseDeclaration"))
    assert decl is not None and decl.get("cardinality") == "multiple"
    assert sorted(v.text or "" for v in decl.iter(t("value"))) == ["a", "b", "d"]
    inter = root.find(f".//{t('choiceInteraction')}")
    assert inter is not None and inter.get("maxChoices") == "0"
    assert len(list(inter)) == 5


def test_true_false_is_localized_and_correct_matches_identifier() -> None:
    files = export_qti21(compat_variant()).files
    for qid, expected in (("KOMPAT-004", "true"), ("KOMPAT-005", "false")):
        root = item(files, qid)
        assert root.find(f".//{t('correctResponse')}/{t('value')}").text == expected  # type: ignore[union-attr]
        labels = {c.get("identifier"): c.text for c in root.iter(t("simpleChoice"))}
        assert labels == {"true": "Sant", "false": "Falskt"}


def test_true_false_english_labels(tmp_path: Path) -> None:
    v = single_variant(tmp_path, {"type": "true_false", "correct": True}, language="en-GB")
    root = item(export_qti21(v).files, "Q-1")
    assert [c.text for c in root.iter(t("simpleChoice"))] == ["True", "False"]


def test_true_false_unsupported_language_aborts(tmp_path: Path) -> None:
    v = single_variant(tmp_path, {"type": "true_false", "correct": True}, language="fi-FI")
    with pytest.raises(ExportError, match="fi-FI"):
        export_qti21(v)


def test_short_answer_variants_and_case_flag() -> None:
    files = export_qti21(compat_variant()).files
    exact = item(files, "KOMPAT-006")
    assert exact.find(f".//{t('textEntryInteraction')}") is not None
    sm = list(exact.iter(t("stringMatch")))
    assert [(s.get("caseSensitive"), s.find(t("baseValue")).text) for s in sm] == [
        ("true", "mkdir")
    ]  # type: ignore[union-attr]

    multi = item(files, "KOMPAT-007")
    assert multi.find(f".//{t('responseIf')}/{t('or')}") is not None
    sm = list(multi.iter(t("stringMatch")))
    assert [(s.get("caseSensitive"), s.find(t("baseValue")).text) for s in sm] == [  # type: ignore[union-attr]
        ("false", "SELinux"),
        ("false", "Security-Enhanced Linux"),
    ]


def test_essay_has_no_response_processing_and_carries_max_score() -> None:
    root = item(export_qti21(compat_variant()).files, "KOMPAT-008")
    assert root.find(f".//{t('extendedTextInteraction')}") is not None
    assert root.find(t("responseProcessing")) is None
    score = [o for o in root.iter(t("outcomeDeclaration")) if o.get("identifier") == "SCORE"][0]
    assert score.get("normalMaximum") == "6.0"
    assert "Förklarar hur kärnan" not in ET.tostring(
        root, encoding="unicode"
    )  # criteria stay private


def test_fill_blank_places_interactions_inline_and_skips_code() -> None:
    root = item(export_qti21(compat_variant()).files, "KOMPAT-009")
    inters = list(root.iter(t("textEntryInteraction")))
    assert [i.get("responseIdentifier") for i in inters] == ["RESPONSE_port", "RESPONSE_ssh_port"]
    code = [c.text for c in root.iter(t("code"))]
    assert code == ["{{exempel}}"]
    assert "{{port}}" not in ET.tostring(root, encoding="unicode")
    assert root.find(f".//{t('responseIf')}/{t('and')}") is not None


def test_matching_pairs_and_shuffled_right_column() -> None:
    variant = compat_variant()
    sel = next(i for i in variant.items if i.question.id == "KOMPAT-010")
    root = item(export_qti21(variant).files, "KOMPAT-010")
    decl = root.find(t("responseDeclaration"))
    assert decl is not None and decl.get("baseType") == "directedPair"
    assert [v.text for v in decl.iter(t("value"))] == ["L1 R1", "L2 R2", "L3 R3", "L4 R4"]
    sets = list(root.iter(t("simpleMatchSet")))
    assert [c.get("identifier") for c in sets[0]] == ["L1", "L2", "L3", "L4"]
    right_texts = ["".join(c.itertext()) for c in sets[1]]
    assert right_texts == list(sel.order or ())
    assert right_texts != [p.right for p in sel.question.pairs]  # type: ignore[union-attr]


def test_ordering_correct_sequence_and_shuffled_presentation() -> None:
    variant = compat_variant()
    sel = next(i for i in variant.items if i.question.id == "KOMPAT-011")
    root = item(export_qti21(variant).files, "KOMPAT-011")
    decl = root.find(t("responseDeclaration"))
    assert decl is not None and decl.get("cardinality") == "ordered"
    assert [v.text for v in decl.iter(t("value"))] == ["I1", "I2", "I3"]
    shown = ["".join(c.itertext()) for c in root.iter(t("simpleChoice"))]
    assert shown == list(sel.order or ())
    assert shown != list(sel.question.items)  # type: ignore[union-attr]


def test_points_are_in_scoring_and_declarations() -> None:
    root = item(export_qti21(compat_variant()).files, "KOMPAT-003")
    outcomes = {o.get("identifier"): o for o in root.iter(t("outcomeDeclaration"))}
    assert outcomes["SCORE"].get("normalMaximum") == "3.0"
    assert outcomes["MAXSCORE"].find(f"{t('defaultValue')}/{t('value')}").text == "3.0"  # type: ignore[union-attr]
    values = [b.text for b in root.find(t("responseProcessing")).iter(t("baseValue"))]  # type: ignore[union-attr]
    assert values == ["3.0", "0.0"]


# --- Markdown, escaping, text ------------------------------------------------------------------


def test_code_block_and_special_characters_survive() -> None:
    files = export_qti21(compat_variant()).files
    root = item(files, "KOMPAT-001")
    pre = root.find(f".//{t('pre')}/{t('code')}")
    assert pre is not None
    assert pre.text == 'for i in {1..5}; do\n    echo "$i"\ndone\n'

    texts = ["".join(c.itertext()) for c in item(files, "KOMPAT-002").iter(t("simpleChoice"))]
    assert "a < b && c > d" in texts
    assert "Tom & Jerry säger \"hej\" och 'tack'" in texts
    assert "Räksmörgås med smör, ål och öl" in texts
    assert "Sökväg: C:\\Temp\\fil.txt" in texts
    raw = files["items/KOMPAT-002.xml"].decode("utf-8")
    assert "&lt;" in raw and "&amp;" in raw and "Räksmörgås" in raw  # UTF-8, escaped XML


def test_markdown_formatting_becomes_xhtml(tmp_path: Path) -> None:
    v = single_variant(
        tmp_path,
        {
            "type": "short_answer",
            "question": "Se **fet**, *kursiv*, `kod` och [länk](https://example.com).\n\n- a\n- b",
            "correct": ["x"],
        },
    )
    root = item(export_qti21(v).files, "Q-1")
    body = root.find(t("itemBody"))
    assert body is not None
    assert body.find(f".//{t('strong')}").text == "fet"  # type: ignore[union-attr]
    assert body.find(f".//{t('em')}").text == "kursiv"  # type: ignore[union-attr]
    assert body.find(f".//{t('a')}").get("href") == "https://example.com"  # type: ignore[union-attr]
    assert [li.text for li in body.iter(t("li"))] == ["a", "b"]


def test_images_abort(tmp_path: Path) -> None:
    v = single_variant(
        tmp_path, {"type": "short_answer", "question": "![x](bild.png)", "correct": ["x"]}
    )
    with pytest.raises(ExportError, match=r"question Q-1: images are not supported"):
        export_qti21(v)


def test_control_characters_abort(tmp_path: Path) -> None:
    v = single_variant(tmp_path, {"type": "short_answer", "question": "Hej\x07", "correct": ["x"]})
    with pytest.raises(ExportError, match="control characters"):
        export_qti21(v)


# --- Strict export -----------------------------------------------------------------------------


def test_partial_scoring_aborts_and_names_every_question(tmp_path: Path) -> None:
    doc = {
        "schema_version": 1,
        "exam": {"id": "e", "title": "E", "language": "sv-SE"},
        "questions": [
            {
                "id": "P-1", "type": "multiple_choice", "points": 3, "question": "Q?",
                "scoring": "partial", "correct": ["a", "b"],
                "options": [{"id": c, "text": c} for c in "abc"],
            },
            {
                "id": "P-2", "type": "fill_blank", "points": 2, "question": "{{x}}",
                "blanks": {"x": {"correct": ["1"]}},  # default scoring is partial
            },
            {
                "id": "P-3", "type": "matching", "points": 2, "question": "M",
                "pairs": [{"left": "a", "right": "b"}, {"left": "c", "right": "d"}],
            },
            {
                "id": "OK-1", "type": "ordering", "points": 2, "question": "O",
                "items": ["a", "b"],
            },
        ],
    }  # fmt: skip
    path = tmp_path / "e.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    variant = generate_variant(validate_file(path, root=tmp_path), seed=1)
    with pytest.raises(ExportError) as err:
        export_qti21(variant)
    message = str(err.value)
    assert all(qid in message for qid in ("P-1", "P-2", "P-3"))
    assert "OK-1" not in message
    assert "all_or_nothing" in message


# --- Report ------------------------------------------------------------------------------------


def test_report_lists_manual_actions_and_contains_no_answers() -> None:
    report = export_qti21(compat_variant()).report
    text = report.render()
    assert "KOMPAT-008" in text  # essay needs manual assessment
    assert "Attempts (1)" in text and "Grading thresholds" in text and "Duration 30 min" in text
    assert "teacher artifact" in text
    for secret in ("mkdir", "SELinux", "Räksmörgås", "model_answer"):
        assert secret not in text
    assert (report.questions, report.points) == (11, 30)


# --- CLI ---------------------------------------------------------------------------------------


def run_export(out: Path, *extra: str) -> Any:
    return runner.invoke(
        app, ["export", str(COMPAT), "-f", "qti21", "-o", str(out), "--root", str(ROOT), *extra]
    )


def test_cli_export_writes_zip_and_report(tmp_path: Path) -> None:
    gen = runner.invoke(app, ["generate", str(COMPAT), "-o", str(tmp_path), "--root", str(ROOT)])
    assert gen.exit_code == 0, gen.output
    result = run_export(tmp_path)
    assert result.exit_code == 0, result.output
    zips = list(tmp_path.glob("*.qti21.zip"))
    assert len(zips) == 1
    assert list(tmp_path.glob("*.qti21.report.txt"))
    with zipfile.ZipFile(zips[0]) as z:
        assert z.testzip() is None
        assert "imsmanifest.xml" in z.namelist()
    # Re-export is byte-identical
    first = zips[0].read_bytes()
    assert run_export(tmp_path).exit_code == 0
    assert zips[0].read_bytes() == first


def test_cli_export_without_manifest_fails_and_writes_nothing(tmp_path: Path) -> None:
    result = run_export(tmp_path)
    assert result.exit_code == 1
    assert "run 'examgen generate' first" in result.output
    assert not list(tmp_path.iterdir())


def test_cli_export_refuses_outdated_manifest(tmp_path: Path) -> None:
    exam = tmp_path / "exam.yaml"
    bank = tmp_path / "bank.yaml"
    bank.write_text((COMPAT.parent / "bank.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    exam.write_text(COMPAT.read_text(encoding="utf-8"), encoding="utf-8")
    out = tmp_path / "o"
    args = ["-o", str(out), "--root", str(tmp_path)]
    assert runner.invoke(app, ["generate", str(exam), *args]).exit_code == 0
    bank.write_text(bank.read_text(encoding="utf-8").replace("points: 2", "points: 3", 1))
    result = runner.invoke(app, ["export", str(exam), "-f", "qti21", *args])
    assert result.exit_code == 1
    assert "have changed" in result.output
    assert not list(out.glob("*.zip"))


def test_cli_export_unsupported_format() -> None:
    result = runner.invoke(app, ["export", str(COMPAT), "-f", "pdf"])
    assert result.exit_code == 1
    assert "Unsupported format" in result.output


def test_cli_export_help() -> None:
    assert runner.invoke(app, ["export", "--help"]).exit_code == 0
