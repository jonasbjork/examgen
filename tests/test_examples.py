"""The shipped examples and compatibility packages must stay valid and exportable."""

import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from examgen.cli import app

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
runner = CliRunner()


def run(*args: str, root: Path = ROOT):
    return runner.invoke(app, [*args, "--root", str(root)])


@pytest.mark.parametrize(
    "path",
    sorted(
        [*EXAMPLES.rglob("*.yaml"), *(ROOT / "compat").rglob("*.yaml")],
        key=lambda p: str(p),
    ),
    ids=lambda p: str(p.relative_to(ROOT)),
)
def test_every_shipped_yaml_file_validates(path: Path) -> None:
    result = run("validate", str(path))
    assert result.exit_code == 0, result.output


def test_example_workflow_final_and_retake(tmp_path: Path) -> None:
    manifests = {}
    for name in ("linux-final", "linux-retake"):
        exam = EXAMPLES / "exams" / f"{name}.yaml"
        out = tmp_path / name
        assert run("generate", str(exam), "-o", str(out)).exit_code == 0
        for args in (("export", "-f", "qti21"), ("export", "-f", "markdown"), ("key",)):
            result = run(args[0], str(exam), *args[1:], "-o", str(out))
            assert result.exit_code == 0, result.output
        with zipfile.ZipFile(next(out.glob("*.qti21.zip"))) as z:
            assert z.testzip() is None
        manifests[name] = next(out.glob("*.manifest.json")).read_text(encoding="utf-8")
    assert manifests["linux-final"] != manifests["linux-retake"]


def test_example_exam_cannot_go_to_gift_and_says_why(tmp_path: Path) -> None:
    exam = EXAMPLES / "exams" / "linux-final.yaml"
    assert run("generate", str(exam), "-o", str(tmp_path)).exit_code == 0
    result = run("export", str(exam), "-f", "gift", "-o", str(tmp_path))
    assert result.exit_code == 1
    assert "has no GIFT equivalent" in result.output or "cannot be expressed" in result.output


def test_example_student_version_has_no_answers(tmp_path: Path) -> None:
    exam = EXAMPLES / "exams" / "linux-final.yaml"
    assert run("generate", str(exam), "-o", str(tmp_path)).exit_code == 0
    assert run("export", str(exam), "-f", "markdown", "-o", str(tmp_path)).exit_code == 0
    text = next(tmp_path.glob("*.student.md")).read_text(encoding="utf-8")
    for secret in ("Förklarar hur kärnan", "En virtuell maskin kör", "EX-0", "pwd` visar"):
        assert secret not in text
