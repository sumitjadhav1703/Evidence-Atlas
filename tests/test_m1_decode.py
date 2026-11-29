import codecs

import pytest

from evidence_atlas.decode import decode


def test_utf32_be_bom_takes_precedence_over_http_and_meta_charsets():
    html = '<meta charset="windows-1252"><p>Malin measured 18 °C.</p>'
    payload = codecs.BOM_UTF32_BE + html.encode("utf-32-be")

    decoded, _, diagnostics = decode(payload, "html", http_charset="iso-8859-15")

    assert decoded == html
    assert not diagnostics


@pytest.mark.parametrize(
    ("payload", "http_charset", "expected"),
    [
        (b'<meta charset="windows-1252"><p>\xa4</p>', "iso-8859-15", "<p>€</p>"),
        (
            b'<!-- <meta charset="windows-1252"> --><meta charset="iso-8859-15"><p>\xa4</p>',
            None,
            "<p>€</p>",
        ),
        (b"<p>\x93field report\x94</p>", None, "<p>“field report”</p>"),
    ],
    ids=[
        "http-charset-before-meta",
        "active-meta-before-fallback",
        "html-windows-1252-fallback",
    ],
)
def test_html_charset_precedence(payload, http_charset, expected):
    decoded, _, diagnostics = decode(payload, "html", http_charset=http_charset)

    assert decoded.endswith(expected)
    assert not diagnostics


# --- Wave 1 · Task 1.3 regressions (H6 strict-first UTF-8 / meta prescan, M8 allowlist) ---


def test_h6_utf8_html_without_declaration_is_not_mojibaked_as_cp1252():
    # H6: UTF-8 HTML with no BOM, no HTTP charset, and no early <meta charset>
    # must decode strictly as UTF-8 instead of silently falling to cp1252.
    html = "<main><p>The range was 4\u20136 \u00b5L, measured by Jos\u00e9.</p></main>"
    decoded, name, diagnostics = decode(html.encode("utf-8"), "html")
    assert decoded == html
    assert name == "utf-8"
    assert not diagnostics


def test_h6_meta_charset_is_found_between_1024_and_4096_bytes():
    # H6: the <meta charset> prescan must reach past the first 1024 bytes.
    filler = ("<!-- " + "padding " * 180 + "-->").encode("ascii")
    assert 1024 < len(filler) < 4096
    payload = filler + b'<meta charset="iso-8859-15"><main><p>\xa4 rate</p></main>'
    decoded, name, diagnostics = decode(payload, "html")
    assert "\u20ac rate" in decoded  # 0xa4 is the euro sign in iso-8859-15
    assert name == "iso8859-15"
    assert not diagnostics


def test_m8_utf7_declaration_is_rejected_as_a_smuggling_vector():
    # M8: utf-7 is banned by HTML5 and must not be honored; the +IKw- stays literal.
    payload = b'<meta charset="utf-7"><main><p>+IKw-</p></main>'
    decoded, name, diagnostics = decode(payload, "html")
    assert "+IKw-" in decoded
    assert "\u20ac" not in decoded
    assert name in {"utf-8", "cp1252"}
    assert "unknown_charset" in {item.code for item in diagnostics}


def test_m8_punycode_declaration_is_rejected():
    payload = b'<meta charset="punycode"><main><p>plain reading</p></main>'
    decoded, name, diagnostics = decode(payload, "html")
    assert "plain reading" in decoded
    assert name in {"utf-8", "cp1252"}
    assert "unknown_charset" in {item.code for item in diagnostics}
