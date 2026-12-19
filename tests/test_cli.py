from typer.testing import CliRunner

from examgen import __version__
from examgen.cli import app

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "examgen" in result.output.lower()


def test_validate_ok(fixtures) -> None:
    result = runner.invoke(app, ["validate", str(fixtures / "banks" / "all-types.yaml")])
    assert result.exit_code == 0
    assert "OK:" in result.output
    assert "8 questions" in result.output


def test_validate_exam_from_banks(fixtures) -> None:
    result = runner.invoke(app, ["validate", str(fixtures / "exams" / "from-banks.yaml")])
    assert result.exit_code == 0
    assert "2 bank(s)" in result.output


def test_validate_failure_has_positive_exit_code(tmp_path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text(
        "schema_version: 1\nbank: {id: b, title: B, language: sv}\nquestions:\n"
        "  - {id: Q-1, type: true_false, points: 0, question: Q, correct: yes}\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["validate", str(bad)])
    assert result.exit_code == 1
    assert "questions[0] (Q-1).points" in result.output
    assert "questions[0] (Q-1).correct" in result.output
    assert "Validation failed: 2 problem(s)." in result.output


def test_validate_missing_file(tmp_path) -> None:
    result = runner.invoke(app, ["validate", str(tmp_path / "nope.yaml")])
    assert result.exit_code == 1
    assert "file not found" in result.output


def test_validate_help() -> None:
    result = runner.invoke(app, ["validate", "--help"])
    assert result.exit_code == 0


def test_stats_for_bank(fixtures) -> None:
    result = runner.invoke(app, ["stats", str(fixtures / "banks" / "all-types.yaml")])
    assert result.exit_code == 0
    assert "8 questions, 19 points" in result.output
    assert "single_choice" in result.output
    assert "filesystems" in result.output


def test_stats_for_exam_from_banks_shows_rules(fixtures) -> None:
    result = runner.invoke(app, ["stats", str(fixtures / "exams" / "from-banks.yaml")])
    assert result.exit_code == 0
    assert "Selection rules" in result.output
    assert "Requested in total: 4 questions" in result.output


def test_stats_invalid_file_fails(tmp_path) -> None:
    f = tmp_path / "x.yaml"
    f.write_text("schema_version: 1\n", encoding="utf-8")
    assert runner.invoke(app, ["stats", str(f)]).exit_code == 1


def test_generate_writes_manifest_and_is_reproducible(fixtures, tmp_path) -> None:
    exam = str(fixtures / "exams" / "from-banks.yaml")
    first = runner.invoke(app, ["generate", exam, "-o", str(tmp_path)])
    assert first.exit_code == 0, first.output
    assert "4 questions" in first.output
    files = list(tmp_path.glob("*.manifest.json"))
    assert len(files) == 1
    content = files[0].read_text(encoding="utf-8")
    second = runner.invoke(app, ["generate", exam, "-o", str(tmp_path)])
    assert second.exit_code == 0
    assert list(tmp_path.glob("*.manifest.json")) == files
    assert files[0].read_text(encoding="utf-8") == content


def test_generate_seed_option_overrides_settings(fixtures, tmp_path) -> None:
    exam = str(fixtures / "exams" / "from-banks.yaml")
    result = runner.invoke(app, ["generate", exam, "--seed", "5", "-o", str(tmp_path)])
    assert result.exit_code == 0
    assert "seed 5" in result.output


def test_generate_default_output_is_under_project_root(fixtures, tmp_path) -> None:
    exam = tmp_path / "exam.yaml"
    exam.write_text(
        (fixtures / "exams" / "standalone.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    result = runner.invoke(app, ["generate", str(exam), "--seed", "1", "--root", str(tmp_path)])
    assert result.exit_code == 0
    assert list((tmp_path / "output" / "synthetic-standalone").glob("*.manifest.json"))


def test_generate_without_seed_fails(fixtures, tmp_path) -> None:
    result = runner.invoke(
        app, ["generate", str(fixtures / "exams" / "standalone.yaml"), "-o", str(tmp_path)]
    )
    assert result.exit_code == 1
    assert "seed is required" in result.output
    assert not list(tmp_path.iterdir())


def test_generate_rejects_a_bank(fixtures, tmp_path) -> None:
    result = runner.invoke(
        app, ["generate", str(fixtures / "banks" / "all-types.yaml"), "--seed", "1"]
    )
    assert result.exit_code == 1
    assert "needs an exam" in result.output


def test_generate_reports_selection_shortfall(tmp_path) -> None:
    bank = tmp_path / "b.yaml"
    bank.write_text(
        "schema_version: 1\nbank: {id: b, title: B, language: sv}\nquestions:\n"
        "  - {id: X, type: true_false, points: 1, category: net, question: Q, correct: true}\n"
        "  - {id: Y, type: true_false, points: 1, category: misc, question: Q, correct: true}\n",
        encoding="utf-8",
    )
    exam = tmp_path / "e.yaml"
    exam.write_text(
        "schema_version: 1\nexam: {id: e, title: E, language: sv}\nbanks: [b.yaml]\nselection:\n"
        "  - {type: true_false, count: 1}\n  - {category: net, count: 1}\n",
        encoding="utf-8",
    )
    outcomes = {
        runner.invoke(
            app,
            [
                "generate",
                str(exam),
                "--seed",
                str(s),
                "-o",
                str(tmp_path / "o"),
                "--root",
                str(tmp_path),
            ],
        ).exit_code
        for s in range(20)
    }
    assert outcomes == {0, 1}
