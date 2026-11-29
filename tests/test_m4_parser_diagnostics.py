"""Parser diagnostics must not depend on the libxml2 build bundled with lxml.

The Windows lxml 6.1.3 wheel bundles libxml2 2.11.9, whose HTML parser reports
HTML5 elements such as <main> and <article> as invalid tags. The macOS and
Linux wheels bundle 2.14.6 and report nothing. Reporting those entries made
identical valid pages differ across operating systems.
"""

from __future__ import annotations

from types import SimpleNamespace

from evidence_atlas.html_capture import _parser_diagnostics


def entry(type_name: str, message: str):
    return SimpleNamespace(type_name=type_name, message=message)


def parser_with(*entries):
    return SimpleNamespace(error_log=list(entries))


def test_unknown_tag_errors_are_not_a_parse_recovery():
    parser = parser_with(
        entry("HTML_UNKNOWN_TAG", "Tag main invalid"),
        entry("HTML_UNKNOWN_TAG", "Tag article invalid"),
    )
    assert _parser_diagnostics(parser) == []


def test_other_parser_errors_still_report_their_own_count():
    parser = parser_with(
        entry("HTML_UNKNOWN_TAG", "Tag main invalid"),
        entry("ERR_TAG_NAME_MISMATCH", "Opening and ending tag mismatch: p and div"),
        entry("ERR_ATTRIBUTE_REDEFINED", "Attribute class redefined"),
    )
    [diagnostic] = _parser_diagnostics(parser)
    assert diagnostic.code == "parse_recovery"
    assert diagnostic.count == 2


def test_the_depth_limit_still_takes_precedence():
    parser = parser_with(entry("HTML_UNKNOWN_TAG", "Tag main invalid"))
    [diagnostic] = _parser_diagnostics(parser, depth_capped=True)
    assert diagnostic.code == "parser_limit"
    parser = parser_with(entry("ERR_RESOURCE_LIMIT", "Excessive depth in document"))
    assert _parser_diagnostics(parser)[0].code == "parser_limit"


# --- Wave 1 · Task 1.3 (F-02): 4-tier HTML extraction fallback ---


def test_unparseable_document_falls_back_to_unescaped_plain_text(monkeypatch):
    from lxml import etree, html

    import evidence_atlas.html_capture as hc

    def raise_parser_error(*args, **kwargs):
        raise etree.ParserError("synthetic unparseable document")

    monkeypatch.setattr(html, "document_fromstring", raise_parser_error)
    monkeypatch.setattr(html, "fragment_fromstring", raise_parser_error)

    _title, blocks, _links, diagnostics, _excluded, _injection = hc.extract_html(
        "<p>Recovered &amp; readable text.</p>", None, high_recall=False
    )
    codes = {item.code for item in diagnostics}
    assert "html_plaintext_fallback" in codes
    assert [block.text for block in blocks] == ["Recovered & readable text."]
