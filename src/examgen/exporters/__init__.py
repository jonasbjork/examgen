"""Exporters turn a finished :class:`~examgen.generator.ExamVariant` into other formats."""

from __future__ import annotations

from dataclasses import dataclass, field


class ExportError(Exception):
    """The exam cannot be represented faithfully in the target format.

    Strict export is the default (``doc/FORMAT.md`` §9.3): nothing is changed silently.
    """


@dataclass
class ExportReport:
    """What a platform user must do or verify after importing. Never contains answers."""

    format: str
    artifact_id: str
    questions: int
    points: int
    manual_actions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def render(self) -> str:
        lines = [
            f"Export report: {self.artifact_id} ({self.format})",
            f"{self.questions} questions, {self.points} points",
        ]
        if self.manual_actions:
            lines += ["", "Manual actions in the learning platform:"]
            lines += [f"- {a}" for a in self.manual_actions]
        if self.notes:
            lines += ["", "Notes and known differences:"]
            lines += [f"- {n}" for n in self.notes]
        return "\n".join(lines) + "\n"
