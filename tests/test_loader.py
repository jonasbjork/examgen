from pathlib import Path

import pytest

from examgen.loader import LoadError, load_yaml_file, parse_yaml, resolve_within_root


def test_booleans_follow_yaml_12() -> None:
    data = parse_yaml("a: true\nb: false\nc: yes\nd: no\ne: on\nf: off\n")
    assert data == {"a": True, "b": False, "c": "yes", "d": "no", "e": "on", "f": "off"}


def test_quoted_values_stay_strings() -> None:
    assert parse_yaml('a: "true"\nb: "53"\nc: "1.0.0"') == {"a": "true", "b": "53", "c": "1.0.0"}


def test_numbers_follow_yaml_12() -> None:
    data = parse_yaml("a: 010\nb: 0o10\nc: 0x1F\nd: 1.5\ne: -3\nf: 1:30")
    assert data == {"a": 10, "b": 8, "c": 31, "d": 1.5, "e": -3, "f": "1:30"}


def test_dates_stay_strings() -> None:
    assert parse_yaml("d: 2026-12-19") == {"d": "2026-12-19"}


def test_null() -> None:
    assert parse_yaml("a: ~\nb: null\nc:") == {"a": None, "b": None, "c": None}


def test_duplicate_keys_rejected() -> None:
    with pytest.raises(LoadError, match="duplicate key 'a'"):
        parse_yaml("a: 1\na: 2\n")


def test_nested_duplicate_keys_rejected() -> None:
    with pytest.raises(LoadError, match="duplicate key"):
        parse_yaml("x:\n  - id: 1\n    id: 2\n")


@pytest.mark.parametrize(
    "text",
    [
        "a: !!python/object/apply:os.system ['echo hi']",
        "a: !!python/name:os.system",
        "a: !custom value",
    ],
)
def test_unsafe_tags_rejected(text: str) -> None:
    with pytest.raises(LoadError):
        parse_yaml(text)


def test_aliases_rejected() -> None:
    with pytest.raises(LoadError, match="aliases"):
        parse_yaml("a: &x [1]\nb: *x\n")


def test_syntax_error_reports_position() -> None:
    with pytest.raises(LoadError, match=r"bad\.yaml:3:1: invalid YAML"):
        parse_yaml("a: 1\nb: [1, 2\n", source="bad.yaml")


def test_swedish_characters_roundtrip(tmp_path: Path) -> None:
    f = tmp_path / "sv.yaml"
    f.write_text("q: Vilket kommando visar åäö ÅÄÖ?\n", encoding="utf-8")
    assert load_yaml_file(f) == {"q": "Vilket kommando visar åäö ÅÄÖ?"}


def test_invalid_utf8_rejected(tmp_path: Path) -> None:
    f = tmp_path / "latin1.yaml"
    f.write_bytes("q: åäö\n".encode("latin-1"))
    with pytest.raises(LoadError, match="not valid UTF-8"):
        load_yaml_file(f)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(LoadError, match="file not found"):
        load_yaml_file(tmp_path / "nope.yaml")


def test_resolve_within_root(tmp_path: Path) -> None:
    (tmp_path / "banks").mkdir()
    (tmp_path / "exams").mkdir()
    ok = resolve_within_root("../banks/a.yaml", tmp_path, base=tmp_path / "exams")
    assert ok == (tmp_path / "banks" / "a.yaml").resolve()


def test_resolve_rejects_escape(tmp_path: Path) -> None:
    with pytest.raises(LoadError, match="outside the project root"):
        resolve_within_root("../../etc/passwd", tmp_path, base=tmp_path / "exams")
    with pytest.raises(LoadError, match="outside the project root"):
        resolve_within_root("/etc/passwd", tmp_path)
