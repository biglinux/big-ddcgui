"""Tests for user-defined custom VCP controls. No GTK, no monitor."""

from __future__ import annotations

from pathlib import Path

import pytest

from big_ddcgui.custom import (
    CustomControl,
    config_path,
    load_custom,
    parse_code,
    parse_custom,
    parse_value,
    save_custom,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("E1", 0xE1), ("e1", 0xE1), ("0xE1", 0xE1), ("10", 0x10), ("ff", 0xFF)],
)
def test_parse_code_ok(text: str, expected: int) -> None:
    assert parse_code(text) == expected


@pytest.mark.parametrize("text", ["", "zz", "100", "1ff"])
def test_parse_code_rejects(text: str) -> None:
    with pytest.raises(ValueError):
        parse_code(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("0x03", 3), ("3", 3), ("0xFF", 255), ("255", 255), ("0", 0)],
)
def test_parse_value_ok(text: str, expected: int) -> None:
    assert parse_value(text) == expected


@pytest.mark.parametrize("text", ["", "0x10000", "70000", "abc"])
def test_parse_value_rejects(text: str) -> None:
    with pytest.raises(ValueError):
        parse_value(text)


def test_parse_custom_skips_malformed() -> None:
    data = {
        "controls": [
            {"code": "E1", "label": "Eco", "value": 3},
            {"code": "ZZ", "label": "bad", "value": 1},  # bad code
            {"code": "10", "label": "", "value": 1},  # empty label
            {"code": "10", "label": "x", "value": 99999},  # out of range
            "not a dict",
        ]
    }
    controls = parse_custom(data)
    assert controls == [CustomControl(code=0xE1, label="Eco", value=3)]


def test_parse_custom_non_dict() -> None:
    assert parse_custom([]) == []
    assert parse_custom({"controls": "nope"}) == []


def test_save_load_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert load_custom() == []  # nothing yet

    controls = [
        CustomControl(code=0xE1, label="Eco mode", value=0x03),
        CustomControl(code=0x60, label="To HDMI-1", value=0x11),
    ]
    save_custom(controls)
    assert config_path() == tmp_path / "big-ddcgui" / "custom.json"
    assert load_custom() == controls


def test_load_custom_corrupt_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = config_path()
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    assert load_custom() == []  # graceful, no raise
