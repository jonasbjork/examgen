"""IMS QTI 2.1 export (``doc/FORMAT.md`` §9.1).

Produces a content package with ``imsmanifest.xml``, ``assessment.xml`` and one
``items/<question id>.xml`` per question. The question order and the answer order
come from the variant's manifest and are written as fixed (``shuffle="false"``), so
the package matches the answer key of the same variant.

Scoring is written as explicit ``responseProcessing`` (no external templates):
full points when the response matches, otherwise zero. ``scoring: partial`` cannot
be represented and aborts the export. All XML is built with ElementTree.
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from ..generator import ExamVariant, SelectedQuestion
from ..models import (
    Essay,
    FillBlank,
    Matching,
    MultipleChoice,
    Ordering,
    ShortAnswer,
    SingleChoice,
    TrueFalse,
)
from . import ExportError, ExportReport
from .xhtml import XML_ILLEGAL, expand_blanks, fill, render_blocks

QTI_NS = "http://www.imsglobal.org/xsd/imsqti_v2p1"
QTI_XSD = "http://www.imsglobal.org/xsd/imsqti_v2p1.xsd"
CP_NS = "http://www.imsglobal.org/xsd/imscp_v1p1"
CP_XSD = "http://www.imsglobal.org/xsd/qti/qtiv2p1/qtiv2p1_imscpv1p2_v1p0.xsd"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

ET.register_namespace("xsi", XSI_NS)

_TRUE_FALSE_LABELS = {"sv": ("Sant", "Falskt"), "en": ("True", "False")}
_XML_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
_TEXT_ENTRY_LENGTH = "20"


@dataclass(frozen=True)
class QtiPackage:
    files: dict[str, bytes]
    report: ExportReport


# --- XML helpers -------------------------------------------------------------------------------


def _q(tag: str) -> str:
    return f"{{{QTI_NS}}}{tag}"


def _el(parent: ET.Element | None, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    node = ET.Element(_q(tag), attrs)
    node.text = text
    if parent is not None:
        parent.append(node)
    return node


def _serialize(root: ET.Element, namespace: str, *, indent: bool) -> bytes:
    # ElementTree only writes a default namespace via the prefix registry; the
    # ``default_namespace`` argument rejects unqualified attribute names.
    ET.register_namespace("", namespace)
    if indent:
        ET.indent(root, space="  ")
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if XML_ILLEGAL.search(data.decode("utf-8")):
        raise ExportError("text contains control characters that are not allowed in XML")
    return data


def _float(value: int) -> str:
    return repr(float(value))


def _language_key(language: str) -> str:
    return language.split("-")[0].lower()


# --- Scoring expressions -----------------------------------------------------------------------


def _variable(parent: ET.Element, identifier: str) -> None:
    _el(parent, "variable", identifier=identifier)


def _match_correct(identifier: str) -> ET.Element:
    node = ET.Element(_q("match"))
    _variable(node, identifier)
    _el(node, "correct", identifier=identifier)
    return node


def _text_equals(identifier: str, variants: list[str], case_sensitive: bool) -> ET.Element:
    """True when the response equals any variant (exact comparison after export)."""
    unique = list(dict.fromkeys(v.strip() for v in variants))
    flag = "true" if case_sensitive else "false"
    options: list[ET.Element] = []
    for variant in unique:
        node = ET.Element(_q("stringMatch"), {"caseSensitive": flag})
        _variable(node, identifier)
        _el(node, "baseValue", variant, baseType="string")
        options.append(node)
    if len(options) == 1:
        return options[0]
    either = ET.Element(_q("or"))
    either.extend(options)
    return either


def _all_of(conditions: list[ET.Element]) -> ET.Element:
    if len(conditions) == 1:
        return conditions[0]
    node = ET.Element(_q("and"))
    node.extend(conditions)
    return node


def _response_processing(parent: ET.Element, condition: ET.Element, points: int) -> None:
    processing = _el(parent, "responseProcessing")
    cond = _el(processing, "responseCondition")
    if_ = _el(cond, "responseIf")
    if_.append(condition)
    for branch, value in ((if_, points), (_el(cond, "responseElse"), 0)):
        outcome = _el(branch, "setOutcomeValue", identifier="SCORE")
        _el(outcome, "baseValue", _float(value), baseType="float")


# --- Items -------------------------------------------------------------------------------------


def _declare_response(
    item: ET.Element, identifier: str, cardinality: str, base_type: str, correct: list[str] | None
) -> None:
    decl = _el(
        item, "responseDeclaration",
        identifier=identifier, cardinality=cardinality, baseType=base_type,
    )  # fmt: skip
    if correct is not None:
        block = _el(decl, "correctResponse")
        for value in correct:
            _el(block, "value", value)


def _declare_outcomes(item: ET.Element, points: int) -> None:
    score = _el(
        item, "outcomeDeclaration",
        identifier="SCORE", cardinality="single", baseType="float", normalMaximum=_float(points),
    )  # fmt: skip
    default = _el(score, "defaultValue")
    _el(default, "value", "0.0")
    maximum = _el(item, "outcomeDeclaration", identifier="MAXSCORE", cardinality="single")
    maximum.set("baseType", "float")
    _el(_el(maximum, "defaultValue"), "value", _float(points))


def _new_item(sel: SelectedQuestion, language: str) -> tuple[ET.Element, ET.Element]:
    q = sel.question
    item = ET.Element(
        _q("assessmentItem"),
        {
            "identifier": q.id,
            "title": q.id,
            "adaptive": "false",
            "timeDependent": "false",
            XML_LANG: language,
            f"{{{XSI_NS}}}schemaLocation": f"{QTI_NS} {QTI_XSD}",
        },
    )
    return item, ET.Element(_q("itemBody"))


def _choice_texts(parent: ET.Element, identifier: str, text: str) -> None:
    choice = _el(parent, "simpleChoice", identifier=identifier)
    fill(choice, text, QTI_NS, inline=True)


def _ordered(sel: SelectedQuestion, ids_by_key: dict[str, str]) -> list[str]:
    assert sel.order is not None
    return [ids_by_key[k] for k in sel.order]


def _choice_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    assert isinstance(q, SingleChoice | MultipleChoice)
    item, body = _new_item(sel, language)
    multiple = isinstance(q, MultipleChoice)
    correct = list(q.correct) if isinstance(q, MultipleChoice) else [q.correct]
    _declare_response(item, "RESPONSE", "multiple" if multiple else "single", "identifier", correct)
    _declare_outcomes(item, q.points)
    item.append(body)
    body.extend(render_blocks(q.question, QTI_NS))
    interaction = _el(
        body, "choiceInteraction",
        responseIdentifier="RESPONSE", shuffle="false", maxChoices="0" if multiple else "1",
    )  # fmt: skip
    texts = {o.id: o.text for o in q.options}
    assert sel.order is not None
    for option_id in sel.order:
        _choice_texts(interaction, option_id, texts[option_id])
    _response_processing(item, _match_correct("RESPONSE"), q.points)
    return item


def _true_false_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    assert isinstance(q, TrueFalse)
    labels = _TRUE_FALSE_LABELS[_language_key(language)]
    item, body = _new_item(sel, language)
    _declare_response(item, "RESPONSE", "single", "identifier", ["true" if q.correct else "false"])
    _declare_outcomes(item, q.points)
    item.append(body)
    body.extend(render_blocks(q.question, QTI_NS))
    interaction = _el(
        body, "choiceInteraction", responseIdentifier="RESPONSE", shuffle="false", maxChoices="1"
    )
    for identifier, label in zip(("true", "false"), labels, strict=True):
        _el(interaction, "simpleChoice", label, identifier=identifier)
    _response_processing(item, _match_correct("RESPONSE"), q.points)
    return item


def _short_answer_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    assert isinstance(q, ShortAnswer)
    item, body = _new_item(sel, language)
    _declare_response(item, "RESPONSE", "single", "string", [q.correct[0].strip()])
    _declare_outcomes(item, q.points)
    item.append(body)
    body.extend(render_blocks(q.question, QTI_NS))
    paragraph = _el(body, "p")
    _el(paragraph, "textEntryInteraction", responseIdentifier="RESPONSE",
        expectedLength=_TEXT_ENTRY_LENGTH)  # fmt: skip
    _response_processing(item, _text_equals("RESPONSE", q.correct, q.case_sensitive), q.points)
    return item


def _essay_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    assert isinstance(q, Essay)
    item, body = _new_item(sel, language)
    _declare_response(item, "RESPONSE", "single", "string", None)
    _declare_outcomes(item, q.points)
    item.append(body)
    body.extend(render_blocks(q.question, QTI_NS))
    _el(body, "extendedTextInteraction", responseIdentifier="RESPONSE", expectedLines="10")
    # No responseProcessing: the score is set by the teacher after manual assessment.
    return item


def _fill_blank_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    assert isinstance(q, FillBlank)
    item, body = _new_item(sel, language)
    for name, blank in q.blanks.items():
        _declare_response(item, f"RESPONSE_{name}", "single", "string", [blank.correct[0].strip()])
    _declare_outcomes(item, q.points)
    item.append(body)

    def interaction(name: str) -> ET.Element:
        return ET.Element(
            _q("textEntryInteraction"),
            {"responseIdentifier": f"RESPONSE_{name}", "expectedLength": _TEXT_ENTRY_LENGTH},
        )

    for block in render_blocks(q.question, QTI_NS, mark_blanks=True):
        expand_blanks(block, interaction)
        body.append(block)
    conditions = [
        _text_equals(f"RESPONSE_{name}", blank.correct, blank.case_sensitive)
        for name, blank in q.blanks.items()
    ]
    _response_processing(item, _all_of(conditions), q.points)
    return item


def _matching_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    assert isinstance(q, Matching)
    item, body = _new_item(sel, language)
    left_ids = {p.left: f"L{i}" for i, p in enumerate(q.pairs, 1)}
    right_ids = {p.right: f"R{i}" for i, p in enumerate(q.pairs, 1)}
    correct = [f"{left_ids[p.left]} {right_ids[p.right]}" for p in q.pairs]
    _declare_response(item, "RESPONSE", "multiple", "directedPair", correct)
    _declare_outcomes(item, q.points)
    item.append(body)
    body.extend(render_blocks(q.question, QTI_NS))
    interaction = _el(
        body, "matchInteraction",
        responseIdentifier="RESPONSE", shuffle="false", maxAssociations=str(len(q.pairs)),
    )  # fmt: skip
    left_set = _el(interaction, "simpleMatchSet")
    for pair in q.pairs:
        choice = _el(left_set, "simpleAssociableChoice", identifier=left_ids[pair.left],
                     matchMax="1")  # fmt: skip
        fill(choice, pair.left, QTI_NS, inline=True)
    right_set = _el(interaction, "simpleMatchSet")
    assert sel.order is not None
    for right in sel.order:
        choice = _el(right_set, "simpleAssociableChoice", identifier=right_ids[right],
                     matchMax="1")  # fmt: skip
        fill(choice, right, QTI_NS, inline=True)
    _response_processing(item, _match_correct("RESPONSE"), q.points)
    return item


def _ordering_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    assert isinstance(q, Ordering)
    item, body = _new_item(sel, language)
    ids = {text: f"I{i}" for i, text in enumerate(q.items, 1)}
    _declare_response(item, "RESPONSE", "ordered", "identifier", [ids[t] for t in q.items])
    _declare_outcomes(item, q.points)
    item.append(body)
    body.extend(render_blocks(q.question, QTI_NS))
    interaction = _el(body, "orderInteraction", responseIdentifier="RESPONSE", shuffle="false")
    for identifier, text in zip(_ordered(sel, ids), sel.order or (), strict=True):
        choice = _el(interaction, "simpleChoice", identifier=identifier)
        fill(choice, text, QTI_NS, inline=True)
    _response_processing(item, _match_correct("RESPONSE"), q.points)
    return item


def _build_item(sel: SelectedQuestion, language: str) -> ET.Element:
    q = sel.question
    if isinstance(q, SingleChoice | MultipleChoice):
        return _choice_item(sel, language)
    if isinstance(q, TrueFalse):
        return _true_false_item(sel, language)
    if isinstance(q, ShortAnswer):
        return _short_answer_item(sel, language)
    if isinstance(q, Essay):
        return _essay_item(sel, language)
    if isinstance(q, FillBlank):
        return _fill_blank_item(sel, language)
    if isinstance(q, Matching):
        return _matching_item(sel, language)
    assert isinstance(q, Ordering)
    return _ordering_item(sel, language)


# --- Package -----------------------------------------------------------------------------------


def _assessment(variant: ExamVariant) -> ET.Element:
    exam = variant.exam
    test = ET.Element(
        _q("assessmentTest"),
        {
            "identifier": variant.manifest.artifact_id,
            "title": exam.exam.title,
            f"{{{XSI_NS}}}schemaLocation": f"{QTI_NS} {QTI_XSD}",
        },
    )
    score = _el(test, "outcomeDeclaration", identifier="SCORE", cardinality="single")
    score.set("baseType", "float")
    part = _el(test, "testPart", identifier="part1", navigationMode="nonlinear",
               submissionMode="simultaneous")  # fmt: skip
    duration = exam.settings.duration if exam.settings else 0
    section = _el(part, "assessmentSection", identifier="section1", title=exam.exam.title,
                  visible="true")  # fmt: skip
    for item in variant.items:
        _el(section, "assessmentItemRef", identifier=item.question.id,
            href=f"items/{item.question.id}.xml")  # fmt: skip
    if duration:
        limits = ET.Element(_q("timeLimits"), {"maxTime": str(duration * 60)})
        part.insert(0, limits)
    processing = _el(test, "outcomeProcessing")
    outcome = _el(processing, "setOutcomeValue", identifier="SCORE")
    _el(_el(outcome, "sum"), "testVariables", variableIdentifier="SCORE")
    return test


def _manifest(variant: ExamVariant) -> ET.Element:
    def cp(tag: str, text: str | None = None, **attrs: str) -> ET.Element:
        node = ET.Element(f"{{{CP_NS}}}{tag}", attrs)
        node.text = text
        return node

    artifact = variant.manifest.artifact_id
    root = cp("manifest", identifier=f"MANIFEST-{artifact}")
    root.set(f"{{{XSI_NS}}}schemaLocation", f"{CP_NS} {CP_XSD}")
    metadata = ET.SubElement(root, f"{{{CP_NS}}}metadata")
    metadata.append(cp("schema", "QTIv2.1 Package"))
    metadata.append(cp("schemaversion", "1.0.0"))
    root.append(cp("organizations"))
    resources = ET.SubElement(root, f"{{{CP_NS}}}resources")

    test = cp("resource", identifier=f"RES-{artifact}", type="imsqti_test_xmlv2p1",
              href="assessment.xml")  # fmt: skip
    test.append(cp("file", href="assessment.xml"))
    for item in variant.items:
        test.append(cp("dependency", identifierref=f"RES-{item.question.id}"))
    resources.append(test)
    for item in variant.items:
        href = f"items/{item.question.id}.xml"
        res = cp("resource", identifier=f"RES-{item.question.id}", type="imsqti_item_xmlv2p1",
                 href=href)  # fmt: skip
        res.append(cp("file", href=href))
        resources.append(res)
    return root


def check_exportable(variant: ExamVariant) -> None:
    """Abort with all problems at once if the variant cannot be represented in QTI 2.1."""
    problems: list[str] = []
    language = variant.exam.exam.language
    if any(isinstance(i.question, TrueFalse) for i in variant.items) and (
        _language_key(language) not in _TRUE_FALSE_LABELS
    ):
        problems.append(f"no Sant/Falskt-style labels are defined for language {language!r}")
    for item in variant.items:
        scoring = getattr(item.question, "scoring", None)
        if scoring == "partial":
            problems.append(
                f"question {item.question.id}: scoring 'partial' is not supported by the QTI "
                "export; set 'scoring: all_or_nothing' or leave it out of this export"
            )
    if problems:
        raise ExportError("cannot export to QTI 2.1:\n" + "\n".join(f"  - {p}" for p in problems))


def _report(variant: ExamVariant) -> ExportReport:
    exam = variant.exam
    settings = exam.settings
    report = ExportReport("qti21", variant.manifest.artifact_id, len(variant.items),
                          variant.total_points)  # fmt: skip
    if settings and settings.duration:
        report.manual_actions.append(
            f"Duration {settings.duration} min is written as a QTI time limit; verify the "
            "time limit after import."
        )
    attempts = settings.attempts if settings else 1
    report.manual_actions.append(
        f"Attempts ({attempts}): not part of the package; set it in the platform's test settings."
    )
    if exam.grading:
        limits = ", ".join(f"{k} {v}%" for k, v in exam.grading.thresholds.items())
        report.manual_actions.append(
            f"Grading thresholds ({limits}): not exported; configure them in the platform."
        )
    essays = [i.question.id for i in variant.items if isinstance(i.question, Essay)]
    if essays:
        report.manual_actions.append(
            "Essay questions are graded manually after the exam: " + ", ".join(essays)
            + ". Criteria and model answers are not exported; use the teacher key."
        )  # fmt: skip
    report.notes.append(
        "Question order and answer order are fixed to match this variant's key; shuffling is "
        "disabled in the package. Enabling shuffling in the platform makes the order differ "
        "from the key."
    )
    if any(isinstance(i.question, ShortAnswer | FillBlank) for i in variant.items):
        report.notes.append(
            "Text answers are compared exactly by the platform. examgen ignores leading and "
            "trailing spaces; the QTI comparison does not trim, so verify how the platform "
            "treats surrounding spaces."
        )
    report.notes.append(
        "The package contains the correct answers. It is a teacher artifact: do not share it "
        "with students."
    )
    return report


def export_qti21(variant: ExamVariant) -> QtiPackage:
    """Build the QTI 2.1 package for a variant. Raises :class:`ExportError`."""
    check_exportable(variant)
    language = variant.exam.exam.language
    files: dict[str, bytes] = {}
    for sel in variant.items:
        try:
            item = _build_item(sel, language)
            files[f"items/{sel.question.id}.xml"] = _serialize(item, QTI_NS, indent=False)
        except ExportError as exc:
            raise ExportError(f"question {sel.question.id}: {exc}") from exc
    files["assessment.xml"] = _serialize(_assessment(variant), QTI_NS, indent=True)
    files["imsmanifest.xml"] = _serialize(_manifest(variant), CP_NS, indent=True)
    return QtiPackage(files, _report(variant))


def _safe_member_name(name: str) -> str:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name or not name:
        raise ExportError(f"unsafe archive member name {name!r}")
    return name


def zip_bytes(files: dict[str, bytes]) -> bytes:
    """Deterministic ZIP: manifest first, sorted names, fixed timestamps."""
    names = sorted(files, key=lambda n: (n != "imsmanifest.xml", n))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            info = zipfile.ZipInfo(_safe_member_name(name), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name])
    return buffer.getvalue()
