# ADR 0002 — Deterministic anchors and exact-substring verification

**Status** Accepted. Anchors and verification shipped at M1 and M2 (commits `53877e3` and `b281876`, 2026-11-27). The fail-closed rules below were added in Wave 1.1 (PR #11, 2026-11-29). The December 2026 bug hunt (B1 to B6, [report](../audit/bug-hunt-2026-12.md)) added the word-boundary rule, the superscript mapping, parser-based literal masking and the wider quotation-mark rules. Audit finding H8 is deferred for an owner decision.

## Context

An agent cites evidence in a Markdown report. A reviewer, or `eatlas check`, must be able to tell whether a cited passage really is in the source. That needs three things:

- A short, stable address for each piece of source text that survives re-running the same capture.
- A matching rule that a person can predict and that cannot be satisfied by text that is not in the source.
- A parser for reports that finds the same quotes and anchors a reader sees in the rendered Markdown, including in hostile reports.

Approximate matching or model-based judgment would accept paraphrases, but the result could not be reproduced exactly and could accept invented text.

## Decision

### Anchors

- A source ID is `S` followed by 1 to 9 digits without a leading zero, and a block ID is `B` with the same rule (`anchors.SOURCE_ID`, `anchors.BLOCK_ID`). An anchor is written `[S<n>#B<m>]` and matched by `anchors.CITATION`.
- Blocks are numbered `B1`, `B2`, ... in output order. `models.Source.validate_block_order` rejects any other sequence and any parent block that does not come before its child. Source IDs must be unique in a pack (`models.Evidence.validate_sources`).
- Offline capture always uses `S1`. A collection assigns `S<n>` in wave reservation order in `crawl.Crawl.observe`, so IDs do not depend on which request finished first.
- The only inputs to anchors are the bytes, the options and the parser. Every source records `capture.PARSER_VERSION` (now `"3"`; it went from `"2"` to `"3"` when the superscript mapping below changed block hashes), so packs made by different parsers can be told apart. No test ties a version change to an anchor change.
- Time stamps come from `capture.captured_at`, which uses `EATLAS_FIXED_CLOCK` when set, so fixed-clock packs are byte-identical. `tools/determinism_manifest.py` and `tests/test_m4_determinism.py` check this across 12 CI lanes.

### Normalization

`anchors.normalize_text` is the single normalization for block hashes (`text_sha256`), quote matching (`check.py`) and injection scanning (`injection_text`):

1. Remove invisible format characters: soft hyphen, Mongolian vowel separator, U+200B to U+200D, U+2060 to U+2064, BOM and Unicode tag characters.
2. Map each superscript character to `^` and each subscript character to `_`, followed by its plain form (`anchors._SCRIPTS`): `10²` becomes `10^2`, `H₂O` becomes `H_2O` and `m⁻¹` becomes `m^-^1`. This covers U+00B2, U+00B3, U+00B9 and the superscripts and subscripts block U+2070 to U+209F (digits, signs, parentheses and letters). Without it NFKC folds `10²` into `102`, so a different number verified (owner decision 2026-12-02, audit B5). Circled and parenthesized digits (`③`, `⑶`) still fold to their digits: they label items, and the folded form keeps their value. Compatibility characters that contain a superscript, such as `㎡`, still fold through NFKC (`m2`). HTML capture follows the same table: text inside `<sup>` and `<sub>` is written with the Unicode form of each character that has one in `_SCRIPTS` (`10<sup>2</sup>` becomes `10²`, `H<sub>2</sub>O` becomes `H₂O`, and ASCII `-` becomes `⁻` or `₋`), and other characters stay plain, as NFKC folds their Unicode forms (`5<sup>th</sup>` becomes `5th`, like `5ᵗʰ`). HTML and Unicode scripts therefore normalize alike, and `10<sup>2</sup>` no longer verifies a quote of `102` (audit A3-2). This change ships in the same unreleased parser version `"3"`.
3. Apply NFKC, then remove the invisible characters again.
4. Fold curly single and double quotes to `'` and `"`, and Unicode hyphens, dashes and minus to `-`.
5. Collapse all whitespace runs to one space and trim.

Case is kept. Bidirectional controls are kept, because they change the visible order of text; a quote that differs from its source only by them must not verify (`tests/test_m2_citations.py::test_h7_bidi_reordered_quote_does_not_verify`).

### Verification

- A quote verifies only when its normalized text is a non-empty substring of the normalized text of the one block it cites, at word boundaries (`check.verify_report`, `check._find`). A quote cannot span two blocks.
- Word boundaries (owner decision 2026-12-02, audit B4, narrowed in review): the character before the match must not continue the word of the quote's first character, and the character after it must not continue the word of its last character. A neighbor continues the word when both it and the quote's edge character are word characters and neither belongs to a script written without spaces between words: Han (with 々, 〆 and 〇), Hiragana, Katakana (with halfwidth forms), Thai, Lao, Khmer, Myanmar and Tibetan (`check._UNSPACED`). The start and end of the block are boundaries. Every occurrence in the block is tried. A word character is a Python `\w` character (letters, digits and underscore in any script) or a combining mark, which continues the word of the letter before it. So `"safe for adults."` does not verify against "unsafe for adults." and `"102"` does not verify against "1102", while `"(safe"` matches "(safe)" and `"成年人是安全"` matches "这种药对成年人是安全的。". `eatlas cite` and `suggested_anchor` use the same rule.
- A bare anchor verifies when the block exists. `eatlas check` reports it but does not judge paraphrase.
- Statuses are `verified`, `not_found` (a quote with no anchor), `anchor_missing` and `quote_mismatch`. The report passes only when there is at least one check and all are verified. Otherwise `eatlas check` exits 4.
- `--fuzzy` adds a separate, bounded `approximate` suggestion and never changes a status (`check._Approximate`).

### Report parsing

- Literal Markdown is masked the way markdown-it parses it, CommonMark with GFM tables (`check._literal_ranges`): fenced and indented code blocks, and the inline code spans, raw HTML (tags and comments), autolinks, and link destinations and titles that markdown-it's own inline parse finds in each paragraph, heading and table cell. Offsets are mapped back from each block's content to the report. A backtick or `<!--` that renders as text masks nothing (audit B1, B2). A processing instruction, CDATA section or declaration is masked only to its first `>`, and a comment to its first `-->` or `--!>`, where HTML parsers end them, even when CommonMark's terminator comes later. In raw HTML blocks only tags and comments are masked; their text stays checked. Tags that GitHub's tag filter shows as text (`script`, `textarea`, `iframe` and others) are never masked. Content that cannot be placed in the report is checked unmasked.
- Container prefixes (`> ` markers, list indentation) on a paragraph's continuation lines are left out of quote text and read as whitespace, so a quote wrapped across block-quote lines verifies (audit B6).
- A quote links to an anchor only across trivial punctuation and whitespace (`check._LINK_GAP`: whitespace, `. , ; : ( )`, em dash, en dash, hyphen).
- Quote spans come from `check._Quotes`, computed right to left in one pass per prose section, so the earliest opener wins and adversarial inputs stay linear. Openers are `"`, `“`, `„`, guillemets `«` and `‹` (closing at `»` and `›`), reversed `»` and `›` (closing at the next guillemet of their kind), corner brackets `「` and `『`, and `❝`. Character references (`&quot;`, `&#34;`, `&#x22;`, `&ldquo;`, `&rdquo;`, `&laquo;` and others) and the fullwidth `＂` are read as the marks they render (audit B3).
- An anchor that no parsed quote reaches but that follows a closing mark (`"` escaped as `\"`, `”`, `“`, a lone `»` or `›`, `」`, `』`, `❞`), across `_LINK_GAP`, emphasis markers `*_~`, masked literals and invisible format characters, takes the phrase back to the nearest mark of the same family as its quote (`check._unparsed`). This covers escaped marks and Swedish and Finnish `”…”`.

### Fail-closed rules

When the report is ambiguous, the checker reports a failure rather than guessing:

- An unclosed `“`, `„`, `«`, `‹`, `「`, `『` or `❝` quote runs to the end of its section and is reported, so a quote inside it cannot verify in its place. A multi-paragraph quotation that closes only in its last paragraph therefore fails. A lone straight `"` is treated as an inch or ditto mark and a lone reversed `»` or `›` as an arrow; both are skipped. (`test_unclosed_curly_or_low_quote_fails_closed`)
- A closing mark other than a straight `"` directly before an anchor, with no matching opening mark, fails closed: the check has an empty quote and is `quote_mismatch` (audit B3). A lone straight or escaped straight mark stays an inch or ditto mark, unless another quotation mark sits between it and the previous quote or anchor, as in `”The drug…" [S1#B1]`; then it fails closed too. Backslash-escaped marks away from an anchor stay literal text, as `REPORT_TEMPLATE.md` recommends.
- An unclosed `<!--` masks nothing, so it cannot hide the rest of the report (audit C1, `test_c1_unclosed_comment_does_not_mask_the_rest_of_the_report`).
- Backticks pair as CommonMark pairs them, regardless of quotes. Two quotes in one paragraph that each contain one unescaped backtick form a code span across them, which masks the anchor between them, and the check fails with exit 4. The escaped form, a backslash before each backtick, verifies.

### H8 deferral

Audit finding H8 proposed giving quotes precedence over code spans so the two-backtick case above would verify. In review that fix let a quote's backtick move a code span over a visible fabricated claim, which then verified (`test_h8_quote_backtick_cannot_shift_a_code_span_over_a_claim`). The fix was reverted. The current behavior fails closed and matches what a reader sees. [The audit ledger](../evidence/audit-ledger.md) records H8 as deferred, and [docs/todo.md](../todo.md#decisions-for-the-owner) asks the owner to choose between accepting it as resolved and adding a hint to the check output. Guard tests: `test_h8_escaped_backticks_in_separate_quotes_verify`, `test_h8_unescaped_backticks_across_quotes_fail_closed`.

## Consequences

- Anyone can re-run `eatlas check` on the same report and pack and get the same result. Results do not depend on a model, a network or the clock.
- The word-boundary rule rejects partial words in spaced scripts only. In scripts written without spaces between words it cannot tell a word from part of one, so there a quote that cuts a word (安全 inside 不安全, "unsafe") still verifies; telling them apart would need word segmentation. Hangul is written with spaces and keeps the rule, so a quote that drops a Korean particle attached to the last word (약 from 약은) fails; quote the whole word with its particle.
- Exact matching rejects paraphrase. Agents must copy quoted words verbatim, use `eatlas cite` to find the block, and label paraphrased claims themselves. Typographic differences (curly quotes, dashes, spacing, compatibility forms, invisible characters) do not cause failures.
- Some legitimate reports fail: multi-paragraph quotations and backticks inside two quotes in one paragraph. Authors fix them by closing each paragraph's quote or escaping the backticks. These are deliberate trade-offs against bypasses.
- Changing `normalize_text` changes every `normalized_text_sha256` and `text_sha256`, so it needs a parser version decision and a determinism check.
- Anchors are stable only for the same bytes, options and parser version. Re-capturing a changed page can renumber its blocks, and a report must be checked against the pack it cites.
