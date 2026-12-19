"""Command-line interface. Keeps no domain logic; delegates to core modules."""

from __future__ import annotations

from pathlib import Path

import typer

from . import __version__
from .exporters import ExportError
from .exporters.gift import gift_report, render_gift
from .exporters.markdown import render_student, render_teacher, student_report
from .exporters.qti21 import export_qti21, zip_bytes
from .generator import (
    ExamVariant,
    GenerationError,
    generate_variant,
    latest_manifest,
    read_manifest,
    restore_variant,
    write_manifest,
)
from .loader import find_project_root
from .models import Exam, QuestionBank
from .reporting import format_stats
from .validator import ValidationResult, validate_file

app = typer.Typer(
    name="examgen",
    help="Karoshi Exam Generator: question banks and exams as YAML.",
    no_args_is_help=True,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"examgen {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", callback=_version_callback, is_eager=True, help="Show version and exit."
    ),
) -> None:
    """Karoshi Exam Generator."""


FileArg = typer.Argument(..., help="Question bank or exam YAML file.")
RootOpt = typer.Option(
    None,
    "--root",
    help="Project root that referenced banks must stay inside "
    "(default: nearest directory with .git or pyproject.toml).",
)


OutputOpt = typer.Option(
    None,
    "--output",
    "-o",
    help="Output directory (default: <project root>/output/<exam id>).",
)


ManifestOpt = typer.Option(
    None,
    "--manifest",
    help="Selection manifest to use (default: the newest in the output directory).",
)


def _fail(message: str) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(1)


def _load_valid(file: Path, root: Path | None) -> ValidationResult:
    result = validate_file(file, root)
    if not result.ok:
        for issue in result.issues:
            typer.echo(str(issue), err=True)
        raise _fail(f"Validation failed: {len(result.issues)} problem(s).")
    return result


def _output_dir(file: Path, root: Path | None, output: Path | None, exam_id: str) -> Path:
    if output is not None:
        return output
    return (root.resolve() if root else find_project_root(file)) / "output" / exam_id


@app.command()
def validate(file: Path = FileArg, root: Path | None = RootOpt) -> None:
    """Validate a question bank or an exam definition."""
    result = _load_valid(file, root)

    doc = result.document
    if isinstance(doc, QuestionBank):
        summary = f"bank {doc.bank.id!r}, {len(doc.questions)} questions"
    else:
        assert isinstance(doc, Exam)
        if doc.questions is not None:
            summary = f"exam {doc.exam.id!r}, {len(doc.questions)} questions"
        else:
            assert doc.selection is not None
            wanted = sum(r.count for r in doc.selection)
            summary = (
                f"exam {doc.exam.id!r}, {wanted} questions selected from "
                f"{len(result.banks)} bank(s)"
            )
    typer.echo(f"OK: {file} ({summary})")


@app.command()
def stats(file: Path = FileArg, root: Path | None = RootOpt) -> None:
    """Show question types, categories, difficulty and points."""
    typer.echo(format_stats(_load_valid(file, root)))


@app.command()
def generate(
    file: Path = typer.Argument(..., help="Exam YAML file."),
    seed: int | None = typer.Option(
        None, "--seed", help="Seed for reproducible selection (overrides settings.seed)."
    ),
    output: Path | None = OutputOpt,
    root: Path | None = RootOpt,
) -> None:
    """Generate an exam variant and save its private selection manifest."""
    result = _load_valid(file, root)
    if not isinstance(result.document, Exam):
        raise _fail(f"{file}: 'generate' needs an exam definition, not a question bank.")
    try:
        variant = generate_variant(result, seed)
    except GenerationError as exc:
        raise _fail(f"Cannot generate: {exc}") from exc

    path = write_manifest(_output_dir(file, root, output, variant.exam.exam.id), variant.manifest)

    seconds, with_time = variant.estimated_seconds
    typer.echo(f"Generated {variant.manifest.artifact_id} (seed {variant.manifest.seed})")
    typer.echo(f"{len(variant.items)} questions, {variant.total_points} points")
    if with_time:
        typer.echo(
            f"Estimated answer time: {seconds / 60:.1f} min "
            f"({with_time} of {len(variant.items)} questions have an estimate)"
        )
    typer.echo(f"Manifest: {path}")


def _restore(
    file: Path, root: Path | None, output: Path | None, manifest: Path | None, command: str
) -> tuple[ExamVariant, Path, Path]:
    """Validate the exam and rebuild the variant from its manifest."""
    result = _load_valid(file, root)
    if not isinstance(result.document, Exam):
        raise _fail(f"{file}: '{command}' needs an exam definition, not a question bank.")
    directory = _output_dir(file, root, output, result.document.exam.id)
    try:
        manifest_file = manifest or latest_manifest(directory)
        return restore_variant(result, read_manifest(manifest_file)), directory, manifest_file
    except GenerationError as exc:
        raise _fail(f"Cannot {command}: {exc}") from exc


def _write(directory: Path, name: str, content: str | bytes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


@app.command()
def export(
    file: Path = typer.Argument(..., help="Exam YAML file."),
    format: str = typer.Option(
        ..., "--format", "-f", help="Export format: qti21, gift or markdown."
    ),
    manifest: Path | None = ManifestOpt,
    output: Path | None = OutputOpt,
    root: Path | None = RootOpt,
) -> None:
    """Export an already generated exam variant (run 'generate' first).

    qti21 writes a ZIP package for itslearning and gift a file for Moodle (both contain
    the answers); markdown writes the student version without answers. Use 'key' for the
    teacher key.
    """
    if format not in ("qti21", "gift", "markdown"):
        raise _fail(f"Unsupported format {format!r}; available: qti21, gift, markdown.")
    variant, directory, manifest_file = _restore(file, root, output, manifest, "export")
    artifact = variant.manifest.artifact_id
    try:
        if format == "qti21":
            package = export_qti21(variant)
            main_path = _write(directory, f"{artifact}.qti21.zip", zip_bytes(package.files))
            report = package.report
        elif format == "gift":
            main_path = _write(directory, f"{artifact}.gift.txt", render_gift(variant))
            report = gift_report(variant)
        else:
            main_path = _write(directory, f"{artifact}.student.md", render_student(variant))
            report = student_report(variant)
    except ExportError as exc:
        raise _fail(f"Cannot export: {exc}") from exc
    report_path = _write(directory, f"{artifact}.{format}.report.txt", report.render())
    typer.echo(f"Exported {artifact} from manifest {manifest_file.name}")
    label = {"qti21": "Package", "gift": "GIFT file", "markdown": "Student version"}[format]
    typer.echo(f"{label}: {main_path}")
    typer.echo(f"Report:  {report_path}")
    if format != "markdown":
        typer.echo("Contains the correct answers: do not share it with students.")


@app.command()
def key(
    file: Path = typer.Argument(..., help="Exam YAML file."),
    manifest: Path | None = ManifestOpt,
    output: Path | None = OutputOpt,
    root: Path | None = RootOpt,
) -> None:
    """Create the teacher key (Markdown) for an already generated exam variant."""
    variant, directory, manifest_file = _restore(file, root, output, manifest, "key")
    try:
        content = render_teacher(variant)
    except ExportError as exc:
        raise _fail(f"Cannot create key: {exc}") from exc
    path = _write(directory, f"{variant.manifest.artifact_id}.key.md", content)
    typer.echo(f"Key for {variant.manifest.artifact_id} from manifest {manifest_file.name}")
    typer.echo(f"Teacher key: {path}")
    typer.echo("Contains the correct answers: do not share it with students.")
