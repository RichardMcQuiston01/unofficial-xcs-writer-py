from __future__ import annotations

import json

import pytest

from unofficial_xcs_writer import (
    XcsFormatError,
    XcsVariable,
    assert_xcs_format,
    extract_xcs_tokens,
    read_xcs_file,
    render_xcs_file,
    replace_tokens,
    validate_xcs_format,
)


def make_template(*texts: str) -> bytes:
    displays = [
        {"id": f"d{index}", "type": "TEXT", "text": text, "x": 1, "y": 2, "style": {}}
        for index, text in enumerate(texts)
    ]
    return json.dumps({"canvasId": "c", "canvas": [{"id": "c", "displays": displays}]}).encode()


def test_replace_tokens_is_single_pass_and_literal() -> None:
    variables = [XcsVariable("A"), XcsVariable("B", "bee")]
    assert replace_tokens("{{A}}-{{B}}", variables, {"A": "{{B}} $& \\1"}) == "{{B}} $& \\1-bee"


def test_replace_tokens_skips_empty_and_unknown_tokens() -> None:
    assert replace_tokens("{{X}} {{}}", [XcsVariable("")], {}) == "{{X}} {{}}"
    assert replace_tokens("{{X}}", [XcsVariable("Y")], {"Y": "y"}) == "{{X}}"


def test_replace_tokens_accepts_dicts_in_both_spellings() -> None:
    variables = [{"token": "A", "defaultValue": "a"}, {"token": "B", "default_value": "b"}]
    assert replace_tokens("{{A}}{{B}}", variables, {}) == "ab"


def test_extract_tokens_unique_in_order() -> None:
    data = make_template("{{First}} {{Last}}", "{{Last}} {{Other}}")
    assert extract_xcs_tokens(data) == ["First", "Last", "Other"]


def test_render_regenerates_glyphs_only_for_changed_text() -> None:
    data = make_template("Hello {{Name}}", "Static")
    project = json.loads(render_xcs_file(data, [XcsVariable("Name")], {"Name": "Jane"}))
    changed, untouched = project["canvas"][0]["displays"]
    assert changed["text"] == "Hello Jane"
    assert len(changed["charJSONs"]) == len("HelloJane")
    assert changed["x"] == changed["charJSONs"][0]["x"]
    assert untouched == {"id": "d1", "type": "TEXT", "text": "Static", "x": 1, "y": 2, "style": {}}


def test_render_uses_supplied_font_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    from unofficial_xcs_writer import substitution

    calls: list[bytes] = []
    real_load_font = substitution.load_font

    def spy(data: bytes) -> object:
        calls.append(data)
        return real_load_font(data)

    monkeypatch.setattr(substitution, "load_font", spy)
    from importlib import resources

    font_bytes = (
        resources.files("unofficial_xcs_writer").joinpath("assets/arimo-regular.woff").read_bytes()
    )
    data = json.dumps(
        {
            "canvas": [
                {
                    "displays": [
                        {"type": "TEXT", "text": "{{A}}", "style": {"fontFamily": "Arial"}},
                        {"type": "TEXT", "text": "{{A}}!", "style": {"fontFamily": "Arial"}},
                    ]
                }
            ]
        }
    ).encode()
    render_xcs_file(data, [XcsVariable("A")], {"A": "x"}, fonts={"Arial": font_bytes})
    assert calls == [font_bytes]  # loaded once, then cached


def test_unicode_round_trip() -> None:
    data = make_template("Ünïcødé {{A}}")
    output = render_xcs_file(data, [XcsVariable("A")], {"A": "日本"})
    assert "Ünïcødé 日本" in output.decode("utf-8")


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"not json", "Not a valid .xcs file"),
        (b"[]", "missing canvas array"),
        (b'{"canvas": {}}', "missing canvas array"),
        (b"\xff\xfe", "not UTF-8"),
    ],
)
def test_invalid_xcs(data: bytes, message: str) -> None:
    assert message in (validate_xcs_format(data) or "")
    with pytest.raises(XcsFormatError, match=message):
        assert_xcs_format(data)
    with pytest.raises(XcsFormatError):
        extract_xcs_tokens(data)


def test_valid_xcs() -> None:
    data = make_template("x")
    assert validate_xcs_format(data) is None
    assert_xcs_format(data)
    assert read_xcs_file(data) == data.decode()
