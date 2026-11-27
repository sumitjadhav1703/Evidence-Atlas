import json
import random
from pathlib import Path

import pytest
from click.testing import CliRunner

from evidence_atlas.anchors import normalize_text
from evidence_atlas.cli import main


@pytest.fixture
def citation_run(tmp_path: Path) -> Path:
    run = tmp_path / "citation run"
    result = CliRunner().invoke(
        main,
        ["capture", "-", "--out", str(run)],
        input=(
            "An exact quote from the synthetic source.\n\n"
            "A second block about barley. The literal [S4#B8] was printed.\n\n"
            "Each exact quote was transcribed by hand.\n\n"
            "Ａ study’s result — measured ３ times."
        ),
    )
    assert result.exit_code == 0, result.output
    return run


def check_report(citation_run: Path, body: str, *options: str, expected_exit: int = 0):
    report = citation_run / "report.md"
    report.write_text(body, encoding="utf-8")
    result = CliRunner().invoke(
        main, ["check", str(report), "--run", str(citation_run), "--json", *options]
    )
    assert result.exit_code == expected_exit, (result.output, result.exception)
    return json.loads(result.stdout)


def test_check_verifies_a_quote_at_the_cited_block(citation_run: Path) -> None:
    result = check_report(citation_run, '"exact quote" [S1#B1]\n')

    assert result["status"] == "verified"
    assert [
        (item["anchor"], item["quote"], item["status"]) for item in result["checks"]
    ] == [("S1#B1", "exact quote", "verified")]


def test_cite_finds_the_anchor_containing_a_quote(citation_run: Path) -> None:
    result = CliRunner().invoke(
        main, ["cite", str(citation_run), "exact quote", "--json"]
    )

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["anchors"] == ["S1#B1", "S1#B3"]


@pytest.mark.parametrize(
    "quote", ["EXACT QUOTE", "synthetic source. A second", "\u2003"]
)
def test_cite_rejects_nonmatching_or_empty_quotes(
    citation_run: Path, quote: str
) -> None:
    result = CliRunner().invoke(main, ["cite", str(citation_run), quote, "--json"])

    assert result.exit_code != 0, result.output
    if quote.strip():
        payload = json.loads(result.stdout)
        assert payload["status"] == "not_found"
        assert payload["anchors"] == []


def test_normalization_is_idempotent_and_preserves_case() -> None:
    randomizer = random.Random(431_489)
    alphabet = (
        "AaZzé\u0301éßİ𝕄Ｍあ京Ａ１２①㎏🙂×‘’‚‛“”„‟‐‑‒–—―−»«\u00a0\u2002\u2028\t\r\n "
    )
    for _ in range(512):
        value = "".join(randomizer.choices(alphabet, k=randomizer.randrange(90)))
        normalized = normalize_text(value)
        assert normalize_text(normalized) == normalized
        assert normalized == " ".join(normalized.split())
    assert normalize_text("A") == "A"
    assert normalize_text("a") == "a"


def test_normalization_equates_compatibility_characters_and_spacing() -> None:
    randomizer = random.Random(487_051)
    alternatives = [
        ("A", "Ａ", "𝔸"),
        ("é", "e\u0301"),
        ("'", "‘", "’", "‚", "‛"),
        ('"', "“", "”", "„", "‟"),
        ("-", "‐", "‑", "‒", "–", "—", "―", "−"),
        ("3", "３", "③"),
        ("kg", "㎏"),
    ]
    whitespace = (" ", "\t", "\r\n", "\u00a0\u3000", "\u2028", " \t  ")
    for _ in range(256):
        varied = randomizer.choice(whitespace).join(
            randomizer.choice(spellings) for spellings in alternatives
        )
        assert normalize_text(f"\t{varied}\u3000") == "A é ' \" - 3 kg"


def test_check_applies_the_same_normalization_to_quotes(citation_run: Path) -> None:
    result = check_report(
        citation_run, "“A study's result - measured 3 times.” [S1#B4]"
    )

    assert [item["status"] for item in result["checks"]] == ["verified"]


def test_check_verifies_bare_anchor_resolution(citation_run: Path) -> None:
    result = check_report(citation_run, "A paraphrase of the reading [S1#B2].")

    assert [
        (item["anchor"], item["quote"], item["status"]) for item in result["checks"]
    ] == [("S1#B2", None, "verified")]


def test_check_links_quote_to_anchor_across_a_line_wrap(citation_run: Path) -> None:
    result = check_report(citation_run, '"exact quote"\n  [S1#B1]')

    assert [(item["status"], item["quote"]) for item in result["checks"]] == [
        ("verified", "exact quote")
    ]


@pytest.mark.parametrize("separator", ["\n\n", " as described by "])
def test_check_requires_an_adjacent_citation_for_a_quote(
    citation_run: Path, separator: str
):
    result = check_report(
        citation_run, f'"exact quote"{separator}[S1#B1]', expected_exit=4
    )

    assert any(
        item["quote"] == "exact quote" and item["status"] == "not_found"
        for item in result["checks"]
    )
    assert all(
        item["quote"] is None
        for item in result["checks"]
        if item["status"] == "verified"
    )


def test_check_ignores_escaped_anchors_and_anchors_inside_code(
    citation_run: Path,
) -> None:
    body = (
        r"Escaped \[S9#B8] and inline `[S2#B5]`."
        "\n\n"
        '```md\n"unverified example" [S4#B6]\n```\n\n'
        '~~~\n"another example" [S6#B6]\n~~~\n\n'
        '"exact quote" [S1#B1]\n'
    )
    result = check_report(citation_run, body)

    assert [
        (item["anchor"], item["quote"], item["status"]) for item in result["checks"]
    ] == [("S1#B1", "exact quote", "verified")]


def test_check_does_not_verify_an_anchor_in_an_html_comment(citation_run: Path) -> None:
    result = check_report(
        citation_run,
        "A claim without visible evidence.\n\n<!-- [S1#B1] -->",
        expected_exit=4,
    )

    assert result["status"] == "not_found"
    assert result["counts"]["verified"] == 0


@pytest.mark.parametrize(
    "fenced_example",
    [
        "> ```text\n> Example anchor [S9#B9]",
        "- ```text\n  Example anchor [S9#B9]\n  ```",
        "1. ```text\n   Example anchor [S9#B9]\n   ```",
        "- ```text\n  Example anchor [S9#B9]",
        "1. ```text\n   Example anchor [S9#B9]",
    ],
    ids=[
        "blockquote-outdent",
        "unordered-block",
        "ordered-block",
        "unordered-outdent",
        "ordered-outdent",
    ],
)
def test_quote_after_container_fence_is_still_checked(
    citation_run: Path, fenced_example: str
) -> None:
    result = check_report(
        citation_run,
        f"Visible claim [S1#B1].\n\n{fenced_example}\n\n"
        '"Imaginary blueberry reading" [S1#B1]\n',
        expected_exit=4,
    )

    assert [
        (item["anchor"], item["quote"], item["status"]) for item in result["checks"]
    ] == [
        ("S1#B1", None, "verified"),
        ("S1#B1", "Imaginary blueberry reading", "quote_mismatch"),
    ]


def test_check_matches_a_quote_that_contains_a_literal_anchor(
    citation_run: Path,
) -> None:
    result = check_report(citation_run, r'"literal \[S4#B8] was printed" [S1#B2]')

    assert [
        (item["anchor"], item["quote"], item["status"]) for item in result["checks"]
    ] == [("S1#B2", "literal [S4#B8] was printed", "verified")]


def test_unmatched_backticks_across_markdown_blocks_do_not_hide_claims(
    citation_run: Path,
) -> None:
    result = check_report(
        citation_run,
        "Visible claim [S1#B1].\n\n# Example opening `\n\n"
        '"Imaginary blueberry reading" [S1#B1]\n\n'
        "## Example closing `\n",
        expected_exit=4,
    )

    assert [
        (item["anchor"], item["quote"], item["status"]) for item in result["checks"]
    ] == [
        ("S1#B1", None, "verified"),
        ("S1#B1", "Imaginary blueberry reading", "quote_mismatch"),
    ]


def test_check_proposes_a_correct_anchor_without_verifying_the_wrong_anchor(
    citation_run: Path,
):
    result = check_report(citation_run, '"about barley" [S1#B4]', expected_exit=4)

    assert result["checks"][0]["status"] == "quote_mismatch"
    assert result["checks"][0]["suggested_anchor"] == "S1#B2"


def test_fuzzy_quote_is_only_an_approximate_suggestion(citation_run: Path) -> None:
    result = check_report(
        citation_run,
        '"An exact quote from the synthetic sources." [S1#B1]',
        "--fuzzy",
        "0.92",
        expected_exit=4,
    )

    (match,) = result["checks"]
    assert match["status"] == "quote_mismatch"
    assert match["approximate"]["anchor"] == "S1#B1"
    assert 0.92 <= match["approximate"]["score"] < 1


def test_seeded_fake_citation_detection_precision_and_recall(
    citation_run: Path,
) -> None:
    randomizer = random.Random(131_881)
    categories = list(range(5)) * 20
    randomizer.shuffle(categories)
    authentic = [
        '"exact quote from the synthetic source" [S1#B1]',
        "“about barley” [S1#B2]",
        r'"literal \[S4#B8] was printed" [S1#B2]',
        '"A study\'s result - measured 3 times." [S1#B4]',
    ]
    detected_errors = false_verified = false_alarms = clean_verified = 0
    for category in categories:
        absent_id = randomizer.randrange(100, 100_000)
        bad_quote, bad_status = [
            (f'"exact quote" [S{absent_id}#B1]', "anchor_missing"),
            (f'"about barley" [S1#B{absent_id}]', "anchor_missing"),
            (f'"results from batch {absent_id}" [S1#B4]', "quote_mismatch"),
            ('"about barley" [S1#B1]', "quote_mismatch"),
            ('"EXACT QUOTE" [S1#B1]', "quote_mismatch"),
        ][category]
        claims = [(randomizer.choice(authentic), "verified"), (bad_quote, bad_status)]
        randomizer.shuffle(claims)
        report = "\n\n".join(markdown for markdown, _ in claims)
        checks = check_report(citation_run, report, expected_exit=4)["checks"]
        assert len(checks) == len(claims), (report, checks)
        for (_, expected), check in zip(claims, checks, strict=True):
            actual = check["status"]
            if expected == "verified":
                if actual == "verified":
                    clean_verified += 1
                else:
                    false_alarms += 1
            elif actual == expected:
                detected_errors += 1
            elif actual == "verified":
                false_verified += 1
    precision = detected_errors / max(detected_errors + false_alarms, 1)
    recall = detected_errors / len(categories)
    print(
        f"{len(categories)} seeded reports: {detected_errors} injected errors correctly detected, "
        f"{false_verified} invalid claims marked verified, {clean_verified} valid controls verified, "
        f"{false_alarms} false alarms, precision={precision:.1%}, recall={recall:.1%}"
    )
    assert recall >= 0.95
    assert false_verified == 0
    assert clean_verified == len(categories)
