"""Safe YAML loading and project-path handling.

PyYAML implements YAML 1.1, where ``yes``/``no``/``on``/``off`` are booleans and
``010`` is an octal number. The format specification requires YAML 1.2 typing,
so this module installs a stricter loader that also rejects duplicate keys,
aliases and any Python-specific tags.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from yaml.events import AliasEvent
from yaml.nodes import MappingNode, Node, ScalarNode


class LoadError(Exception):
    """A file could not be read or parsed. The message is safe to show to users."""


_BOOL_RE = re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$")
_INT_RE = re.compile(r"^(?:[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+)$")
_FLOAT_RE = re.compile(
    r"^(?:[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?"
    r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$"
)


class _Yaml12SafeLoader(yaml.SafeLoader):
    """SafeLoader with YAML 1.2 core-schema scalars and strict structure checks."""

    # Copy the resolver table so changes do not leak into PyYAML's SafeLoader.
    yaml_implicit_resolvers = {
        k: list(v) for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }

    def compose_node(self, parent: Node | None, index: Any) -> Node | None:
        if self.check_event(AliasEvent):
            event = self.peek_event()
            raise yaml.constructor.ConstructorError(
                None, None, "aliases are not allowed", event.start_mark
            )
        return super().compose_node(parent, index)

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            if not isinstance(key_node, ScalarNode):
                continue
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping",
                    node.start_mark,
                    f"duplicate key {key!r}",
                    key_node.start_mark,
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _construct_int(loader: yaml.SafeLoader, node: ScalarNode) -> int:
    value = str(loader.construct_scalar(node))
    if value.startswith(("0o", "0x")):
        return int(value, 0)
    return int(value, 10)


def _install_yaml12_resolvers() -> None:
    # Drop the YAML 1.1 implicit types we replace (bool/int/float), and timestamps,
    # which are not part of the 1.2 core schema: dates stay plain strings.
    drop = {
        "tag:yaml.org,2002:bool",
        "tag:yaml.org,2002:int",
        "tag:yaml.org,2002:float",
        "tag:yaml.org,2002:timestamp",
    }
    table = _Yaml12SafeLoader.yaml_implicit_resolvers
    for first in list(table):
        table[first] = [(tag, rx) for tag, rx in table[first] if tag not in drop]
        if not table[first]:
            del table[first]

    def add(tag: str, regexp: re.Pattern[str], first: str) -> None:
        _Yaml12SafeLoader.add_implicit_resolver(tag, regexp, list(first))

    add("tag:yaml.org,2002:bool", _BOOL_RE, "tTfF")
    add("tag:yaml.org,2002:int", _INT_RE, "-+0123456789")
    add("tag:yaml.org,2002:float", _FLOAT_RE, "-+0123456789.")
    _Yaml12SafeLoader.add_constructor("tag:yaml.org,2002:int", _construct_int)


_install_yaml12_resolvers()


def parse_yaml(text: str, *, source: str = "<string>") -> Any:
    """Parse YAML text with the strict loader. Raises :class:`LoadError`."""
    try:
        return yaml.load(text, Loader=_Yaml12SafeLoader)  # noqa: S506 - safe subclass
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"{source}:{mark.line + 1}:{mark.column + 1}" if mark else source
        problem = getattr(exc, "problem", None) or str(exc)
        raise LoadError(f"{where}: invalid YAML: {problem}") from exc


def resolve_within_root(path: str | Path, root: Path, *, base: Path | None = None) -> Path:
    """Resolve ``path`` against ``base`` (default ``root``); it must stay inside ``root``."""
    root = root.resolve()
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = (base or root) / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise LoadError(f"path {str(path)!r} is outside the project root")
    return resolved


def load_yaml_file(path: str | Path) -> Any:
    """Read a UTF-8 YAML file and parse it. Raises :class:`LoadError`."""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except FileNotFoundError:
        raise LoadError(f"{p}: file not found") from None
    except OSError as exc:
        raise LoadError(f"{p}: cannot read file: {exc.strerror}") from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LoadError(f"{p}: not valid UTF-8 (byte offset {exc.start})") from exc
    return parse_yaml(text, source=str(p))


def find_project_root(start: str | Path) -> Path:
    """Nearest ancestor of ``start`` containing ``.git`` or ``pyproject.toml``.

    Falls back to the directory of ``start`` when no marker is found.
    """
    p = Path(start).resolve()
    here = p if p.is_dir() else p.parent
    for candidate in (here, *here.parents):
        if (candidate / ".git").exists() or (candidate / "pyproject.toml").exists():
            return candidate
    return here
