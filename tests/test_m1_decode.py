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
