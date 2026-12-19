"""Markdown to namespaced XHTML elements, without raw HTML.

Raw HTML in the source is escaped as text (and is rejected by the validator
anyway). Output is parsed back into an XML tree so that callers never build
markup by string concatenation.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable

from markdown_it import MarkdownIt

from . import ExportError

BLANK_OPEN = ""
BLANK_CLOSE = ""

_PLACEHOLDER = re.compile(r"\{\{([A-Za-z][A-Za-z0-9_]*)\}\}")
_MARKED = re.compile(f"{BLANK_OPEN}([A-Za-z][A-Za-z0-9_]*){BLANK_CLOSE}")

XML_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

_md = MarkdownIt("commonmark", {"html": False, "xhtmlOut": True})


def render_blocks(text: str, namespace: str, *, mark_blanks: bool = False) -> list[ET.Element]:
    """Render Markdown to a list of block elements in ``namespace``.

    With ``mark_blanks`` every ``{{name}}`` outside code is replaced by a private
    marker that :func:`expand_blanks` turns into an interaction element.
    """
    if BLANK_OPEN in text or BLANK_CLOSE in text:
        raise ExportError("text contains reserved private-use characters (U+E000/U+E001)")
    if XML_ILLEGAL.search(text):
        raise ExportError("text contains control characters that are not allowed in XML")
    tokens = _md.parse(text)
    if mark_blanks:
        for token in tokens:
            for child in token.children or []:
                if child.type == "text":
                    child.content = _PLACEHOLDER.sub(
                        lambda m: f"{BLANK_OPEN}{m.group(1)}{BLANK_CLOSE}", child.content
                    )
    html = _md.renderer.render(tokens, _md.options, {})
    root = ET.fromstring(f'<div xmlns="{namespace}">{html}</div>')
    if any(el.tag.endswith("}img") for el in root.iter()):
        raise ExportError("images are not supported in the export")
    return list(root)


def fill(parent: ET.Element, text: str, namespace: str, *, inline: bool = False) -> None:
    """Append rendered Markdown to ``parent``. ``inline`` unwraps a single paragraph."""
    blocks = render_blocks(text, namespace)
    if inline and len(blocks) == 1 and blocks[0].tag == f"{{{namespace}}}p":
        p = blocks[0]
        parent.text = p.text
        parent.extend(list(p))
        return
    parent.extend(blocks)


def _split_marked(text: str | None) -> tuple[str | None, list[tuple[str, str | None]]]:
    if not text:
        return text, []
    parts = _MARKED.split(text)  # [text, name, text, name, text, ...]
    pairs = [(parts[i], parts[i + 1] or None) for i in range(1, len(parts), 2)]
    return parts[0] or None, pairs


def expand_blanks(element: ET.Element, make_interaction: Callable[[str], ET.Element]) -> None:
    """Replace blank markers in the text of ``element`` and its descendants."""
    first, rest = _split_marked(element.text)
    element.text = first
    children: list[ET.Element] = []
    for name, after in rest:
        node = make_interaction(name)
        node.tail = after
        children.append(node)
    for child in list(element):
        expand_blanks(child, make_interaction)
        tail_first, tail_rest = _split_marked(child.tail)
        child.tail = tail_first
        children.append(child)
        for name, after in tail_rest:
            node = make_interaction(name)
            node.tail = after
            children.append(node)
    element[:] = children
