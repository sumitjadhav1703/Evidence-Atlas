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


# --- Wave 1 · Task 1.3 review: WHATWG label -> encoding mapping (finding 5) ---


def _codes(diagnostics):
    return {item.code for item in diagnostics}


@pytest.mark.parametrize("via", ["http", "meta"])
def test_review5_gb2312_label_round_trips_chinese(via):
    text = "\u4e2d\u6587\u6d4b\u8bd5\u62a5\u544a"  # 中文测试报告
    body = f"<main><p>{text}</p></main>".encode("gb2312")
    if via == "http":
        decoded, _, diagnostics = decode(body, "html", http_charset="gb2312")
    else:
        decoded, _, diagnostics = decode(b'<meta charset="gb2312">' + body, "html")
    assert text in decoded
    assert "unknown_charset" not in _codes(diagnostics)


@pytest.mark.parametrize(
    ("label", "text", "codec"),
    [
        ("windows-31j", "\u65e5\u672c\u8a9e\u306e\u5831\u544a", "cp932"),
        ("iso-8859-9", "\u011fe\u015fit \u0130stanbul", "cp1254"),
        ("tis-620", "\u0e20\u0e32\u0e29\u0e32\u0e44\u0e17\u0e22", "cp874"),
        ("big5-hkscs", "\u9999\u6e2f\u5831\u544a", "big5hkscs"),
        (" GB2312 ", "\u4e2d\u6587", "gb2312"),
        ("Shift_JIS", "\u65e5\u672c", "cp932"),
        ("euc-kr", "\ud55c\uad6d\uc5b4", "cp949"),
        ("x-mac-cyrillic", "\u0420\u0443\u0441", "mac_cyrillic"),
    ],
)
def test_review5_whatwg_labels_decode(label, text, codec):
    payload = f"<main><p>{text}</p></main>".encode(codec)
    decoded, _, diagnostics = decode(payload, "html", http_charset=label)
    assert text in decoded
    assert "unknown_charset" not in _codes(diagnostics)


@pytest.mark.parametrize("label", ["latin1", "iso-8859-1", "us-ascii", "ASCII"])
def test_review5_latin1_family_maps_to_windows_1252_without_diagnostic(label):
    payload = f'<meta charset="{label}"><p>caf\xe9 \x93q\x94</p>'.encode("latin-1")
    decoded, name, diagnostics = decode(payload, "html")
    assert "caf\u00e9 \u201cq\u201d" in decoded
    assert name == "cp1252"
    assert not diagnostics


@pytest.mark.parametrize(
    "label", ["utf-7", "iso-2022-kr", "hz-gb-2312", "replacement", "x-user-defined"]
)
def test_review5_refused_labels_fall_back(label):
    payload = f'<meta charset="{label}"><p>+IKw- plain</p>'.encode("ascii")
    decoded, name, diagnostics = decode(payload, "html")
    assert "+IKw- plain" in decoded
    assert name == "utf-8"
    assert "unknown_charset" in _codes(diagnostics)


def test_review5_meta_utf16_label_is_treated_as_utf8():
    # WHATWG prescan: a <meta> naming UTF-16 is necessarily wrong for an
    # ASCII-compatible byte stream, so it is read as UTF-8.
    payload = '<meta charset="utf-16le"><p>caf\u00e9</p>'.encode()
    payload += b" " * (len(payload) % 2)  # even length: utf-16le decodes strictly
    assert len(payload) % 2 == 0
    decoded, name, diagnostics = decode(payload, "html")
    assert "caf\u00e9" in decoded
    assert name == "utf-8"
    assert not diagnostics
