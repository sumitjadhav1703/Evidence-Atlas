"""M4 benchmark corpus: at least 40 labeled synthetic fixtures that cannot drift."""

from __future__ import annotations

import json
import re
from collections import Counter
from html.parser import HTMLParser

import pytest
from _tools import BENCH, load_bench

CORPUS = BENCH / "corpus"
KINDS = ("article", "docs", "table", "card")


@pytest.fixture(scope="module")
def maker():
    return load_bench("make_corpus")


@pytest.fixture(scope="module")
def labels():
    return json.loads((CORPUS / "labels.json").read_text(encoding="utf-8"))


class Visible(HTMLParser):
    """Collect text and table cells the way a reader sees them."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.cells = 0
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self._skip += 1
        if tag in {"td", "th"}:
            self.cells += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def visible(html: str) -> tuple[str, int]:
    parser = Visible()
    parser.feed(html)
    return " ".join(" ".join(parser.text).split()), parser.cells


def collapse(text: str) -> str:
    return " ".join(text.split())


def fixtures(labels):
    return labels["fixtures"]


def test_corpus_has_at_least_forty_fixtures_with_ten_of_each_kind(labels):
    counts = Counter(item["kind"] for item in fixtures(labels))
    assert sum(counts.values()) >= 40
    assert set(counts) == set(KINDS)
    assert all(counts[kind] >= 10 for kind in KINDS), counts


def test_every_html_file_is_labeled_exactly_once_and_vice_versa(labels):
    listed = [item["file"] for item in fixtures(labels)]
    assert len(listed) == len(set(listed))
    on_disk = sorted(path.name for path in CORPUS.glob("*.html"))
    assert sorted(listed) == on_disk


def test_label_fields_are_complete(labels):
    assert labels["schema"] == "bench-labels/1"
    for item in fixtures(labels):
        name = item["file"]
        assert item["kind"] in KINDS, name
        assert item["must_recall"], name
        assert item["boilerplate"], name
        assert len(item["must_recall"]) == len(set(item["must_recall"])), name
        assert all(
            isinstance(text, str) and text.strip() for text in item["must_recall"]
        )
        if item["kind"] == "table":
            assert item["tables"], name
            for table in item["tables"]:
                assert table, name
                for cell in table:
                    row, col, rowspan, colspan, header, text = cell
                    assert min(row, col, rowspan, colspan) >= 1
                    assert isinstance(header, bool) and text.strip()
        else:
            assert item["tables"] == [], name


def test_labels_describe_what_the_fixture_actually_contains(labels):
    for item in fixtures(labels):
        html = (CORPUS / item["file"]).read_text(encoding="utf-8")
        text, _ = visible(html)
        for expected in item["must_recall"]:
            assert collapse(expected) in text, (item["file"], expected)
        for boilerplate in item["boilerplate"]:
            assert collapse(boilerplate) in text, (item["file"], boilerplate)
            assert not any(boilerplate in expected for expected in item["must_recall"])


class Chrome(HTMLParser):
    """Collect each text node outside the element with id="main".

    Button captions are controls, not labeled page text, so they are skipped.
    """

    VOID = frozenset({"meta", "br", "img", "hr", "input", "link"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.nodes: list[str] = []
        self._stack: list[str] = []
        self._main_depth: int | None = None
        self._button = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        self._stack.append(tag)
        if self._main_depth is None and dict(attrs).get("id") == "main":
            self._main_depth = len(self._stack)
        if tag == "button":
            self._button += 1

    def handle_endtag(self, tag):
        if tag in self.VOID or not self._stack:
            return
        if self._main_depth == len(self._stack):
            self._main_depth = None
        if tag == "button":
            self._button -= 1
        self._stack.pop()

    def handle_data(self, data):
        text = collapse(data)
        inside_body = "body" in self._stack
        if text and inside_body and self._main_depth is None and not self._button:
            self.nodes.append(text)


def chrome_nodes(html: str) -> list[str]:
    parser = Chrome()
    parser.feed(html)
    return parser.nodes


def test_every_chrome_string_in_the_html_is_labeled_boilerplate(labels):
    """H20: the reverse of the label check, HTML chrome -> labels.json boilerplate."""
    unlabeled = []
    for item in fixtures(labels):
        html = (CORPUS / item["file"]).read_text(encoding="utf-8")
        boilerplate = [collapse(text) for text in item["boilerplate"]]
        for node in chrome_nodes(html):
            if not any(node in label for label in boilerplate):
                unlabeled.append((item["file"], node))
    assert unlabeled == []


def test_no_chrome_string_is_repeated_on_a_page(labels):
    """H20: even docs pages used to repeat the sidebar links in a related aside."""
    repeated = []
    for item in fixtures(labels):
        html = (CORPUS / item["file"]).read_text(encoding="utf-8")
        counts = Counter(chrome_nodes(html))
        repeated += [(item["file"], text) for text, n in counts.items() if n > 1]
    assert repeated == []


def test_table_goldens_match_the_cells_in_the_html(labels):
    for item in fixtures(labels):
        if item["kind"] != "table":
            continue
        html = (CORPUS / item["file"]).read_text(encoding="utf-8")
        _, cells = visible(html)
        golden = [cell for table in item["tables"] for cell in table]
        assert cells == len(golden), item["file"]
        spans = sum(1 for cell in golden if cell[2] > 1 or cell[3] > 1)
        rowspans = len(re.findall(r"(?:rowspan|colspan)=", html))
        assert rowspans >= spans, item["file"]
    spanning = [
        item["file"]
        for item in fixtures(labels)
        if item["kind"] == "table"
        and any(
            cell[2] > 1 or cell[3] > 1 for table in item["tables"] for cell in table
        )
    ]
    assert len(spanning) >= 4


def test_fixtures_are_portable_utf8_without_real_hosts(labels):
    for path in sorted(CORPUS.iterdir()):
        data = path.read_bytes()
        assert b"\r" not in data and not data.startswith(b"\xef\xbb\xbf"), path.name
        text = data.decode("utf-8")
        for url in re.findall(r"https?://[^\s\"'<>)]+", text):
            assert re.match(r"https?://[a-z0-9.-]*\.invalid(?:[/:]|$)", url), (
                path.name,
                url,
            )
        assert re.search(r"[\w.]+@[\w.]+\.\w+", text) is None, path.name


def test_fixture_text_has_no_hidden_or_control_characters(labels):
    import unicodedata

    for path in sorted(CORPUS.glob("*.html")):
        for char in path.read_text(encoding="utf-8"):
            if char in "\n\t":
                continue
            assert unicodedata.category(char) not in {"Cc", "Cf", "Co"}, (
                path.name,
                hex(ord(char)),
            )


def test_committed_corpus_equals_the_generator_output(maker):
    generated = maker.generate()
    on_disk = {
        path.name: path.read_bytes() for path in CORPUS.iterdir() if path.is_file()
    }
    assert generated.keys() == on_disk.keys()
    for name, data in generated.items():
        assert data == on_disk[name], f"{name} drifted; rerun bench/make_corpus.py"


def test_generator_output_is_repeatable(maker):
    assert maker.generate() == maker.generate()
