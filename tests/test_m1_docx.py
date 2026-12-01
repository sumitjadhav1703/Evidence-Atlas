import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from click.testing import CliRunner

from evidence_atlas.cli import main

FIXED_TIME = "2025-05-11T12:30:00Z"
FIELD_RECORD = b"""
<main>
  <h1>Creek temperatures</h1>
  <p>Readings from the upstream station.</p>
  <table>
    <thead>
      <tr><th rowspan="2">Station</th><th colspan="2">Temperature</th></tr>
      <tr><th>Morning</th><th>Evening</th></tr>
    </thead>
    <tbody><tr><td>Creek</td><td>20 &deg;C</td><td>23 &deg;C</td></tr></tbody>
  </table>
  <p>See <a href="https://example.invalid/readings">the field record</a>.</p>
  <p>Literal &lt;img src="https://example.invalid/image.png"&gt; and
    &lt;script&gt;fixture()&lt;/script&gt;.</p>
  <img src="https://example.invalid/image.png">
</main>
"""


def capture(runner, run, payload, *, format_name):
    result = runner.invoke(
        main,
        ["capture", "-", "--format", format_name, "--out", str(run)],
        input=payload,
        env={"EATLAS_FIXED_CLOCK": FIXED_TIME},
    )
    assert result.exit_code == 0, (result.output, result.exception)
    assert json.loads(result.stdout)["outcome"] == "ok"


def export(runner, run, *options):
    result = runner.invoke(main, ["export", str(run), "--to", "docx", *options])
    assert result.exit_code == 0, (result.output, result.exception)
    # docx prints its path as text unless --json asks for metadata (H12).
    if "--json" in options:
        path = Path(json.loads(result.stdout)["path"])
    else:
        path = Path(result.stdout.strip())
    assert path.resolve() == (run / "evidence.docx").resolve()
    assert path.is_file()
    return path


def assert_inert_package(path):
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        names = archive.namelist()
        assert all("vbaproject" not in name.lower() for name in names)
        assert all(not name.startswith("word/embeddings/") for name in names)
        content_types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
        for node in content_types:
            content_type = node.get("ContentType", "").lower()
            assert "macroenabled" not in content_type
            assert "vba" not in content_type
        for name in names:
            if name.endswith(".rels"):
                relationships = ElementTree.fromstring(archive.read(name))
                assert all(
                    relation.get("TargetMode", "").lower() != "external"
                    for relation in relationships
                )
        body = ElementTree.fromstring(archive.read("word/document.xml"))
        active_elements = {
            "altChunk",
            "drawing",
            "fldChar",
            "fldSimple",
            "hyperlink",
            "img",
            "instrText",
            "object",
            "pict",
            "script",
        }
        assert active_elements.isdisjoint(
            node.tag.rsplit("}", 1)[-1] for node in body.iter()
        )


def test_docx_round_trip_preserves_anchored_prose_and_merged_cells(tmp_path):
    runner = CliRunner()
    run = tmp_path / "run"
    capture(runner, run, FIELD_RECORD, format_name="html")
    canonical = (run / "evidence.json").read_bytes()

    path = export(runner, run)

    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(path)
    prose = [paragraph.text for paragraph in document.paragraphs]
    assert sum(line.startswith("Untrusted content.") for line in prose) == 1
    expected_prose = [
        "[S1#B1] Creek temperatures",
        "[S1#B2] Readings from the upstream station.",
        "[S1#B10] See the field record.",
        (
            '[S1#B11] Literal <img src="https://example.invalid/image.png"> '
            "and <script>fixture()</script>."
        ),
    ]
    assert [line for line in prose if line.startswith("[S1#")] == expected_prose
    (table,) = document.tables
    station, temperature = "[S1#B3] Station", "[S1#B4] Temperature"
    assert [[cell.text for cell in row.cells] for row in table.rows] == [
        [station, temperature, temperature],
        [station, "[S1#B5] Morning", "[S1#B6] Evening"],
        ["[S1#B7] Creek", "[S1#B8] 20 °C", "[S1#B9] 23 °C"],
    ]
    ordered_evidence = [
        item.text if isinstance(item, Paragraph) else "merged table"
        for item in document.iter_inner_content()
        if isinstance(item, Table)
        or (isinstance(item, Paragraph) and item.text.startswith("[S1#"))
    ]
    assert ordered_evidence == [
        *expected_prose[:2],
        "merged table",
        *expected_prose[2:],
    ]
    assert_inert_package(path)

    first_export = path.read_bytes()
    assert export(runner, run, "--json").read_bytes() == first_export
    assert (run / "evidence.json").read_bytes() == canonical


def test_docx_wide_table_fallback_keeps_cells_and_following_prose(tmp_path):
    runner = CliRunner()
    run = tmp_path / "run"
    payload = (
        b'<main><table><tr><td colspan="1000">Wide reading.</td></tr></table>'
        b"<p>Following observation.</p></main>"
    )
    capture(runner, run, payload, format_name="html")

    path = export(runner, run)

    from docx import Document

    document = Document(path)
    prose = [paragraph.text for paragraph in document.paragraphs]
    assert not document.tables
    assert "Table shown as labeled cells." in prose
    assert [line for line in prose if line.startswith("[S1#")] == [
        "[S1#B1] Cell r1 c1 (1×1000) Wide reading.",
        "[S1#B2] Following observation.",
    ]


def test_docx_displays_xml_forbidden_characters_as_literal_escapes(tmp_path):
    runner = CliRunner()
    run = tmp_path / "run"
    reading = "Field\x00 reading\ufffe remains legible."
    capture(runner, run, reading.encode("utf-8"), format_name="text")

    path = export(runner, run)

    from docx import Document

    assert [
        paragraph.text
        for paragraph in Document(path).paragraphs
        if paragraph.text.startswith("[S1#")
    ] == [r"[S1#B1] Field\u0000 reading\uFFFE remains legible."]
    evidence = json.loads((run / "evidence.json").read_bytes())
    assert evidence["sources"][0]["blocks"][0]["text"] == reading
