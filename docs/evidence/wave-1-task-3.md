# Wave 1 · Task 1.3 · HTML capture and charset hardening

Branch `fix/wave1-task3-html-decode`, from `main` at `fc47009` (merge of PR #12).
Findings H3, H4, H5, H6, M4, M5, M6, M7, M8, L2, L4, L5 and the F-02 four-tier
HTML extraction fallback from the [audit](../audit/evidence-atlas-audit.md).
Ledger: [audit-ledger.md](audit-ledger.md) (coordinator-owned).

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5,
lxml/trafilatura from the locked runtime set.

## Baseline

On `fc47009` the offline suite gave 699 passed, 11 skipped; the loopback suite
(`tests/test_m2_collect.py`) 5 passed; `ruff check`/`format` clean.

## Regressions first

New tests were written against the unmodified code and observed to fail before
any production change (except the guards noted below). Added tests live in
`tests/test_m1_decode.py`, `tests/test_m1_capture.py`,
`tests/test_m4_parser_diagnostics.py`, and an appended section at the end of
`tests/test_m2_fetch.py`. Two existing tests that encoded the old
hidden-text-leaks behavior were updated (see "Intentional test changes").

| Finding | Test node id(s) | Observed pre-fix failure |
| --- | --- | --- |
| H3 | `test_m1_capture.py::test_h3_hidden_text_is_excluded_from_blocks_but_still_flags_injection`, `::test_h3_high_recall_still_excludes_hidden_text` | Hidden `<p hidden>`/`display:none` text was emitted into the blocks; `skip()` set `self.hidden` but returned `False`. |
| H4 | `test_m1_capture.py::test_h4_inline_style_variants_are_detected_as_hidden[...]` (15 cases), `::test_h4_visible_styles_are_not_false_positives[fill-opacity:0, margin-left:-100px]`, `::test_h4_style_block_class_rule_hides_matching_element` | `opacity:0.0`/`.0`, `font-size:0.0px`, `color:transparent`/`rgba(...,0)`, `text-indent:-9999px`, `clip-path:inset(100%)`, `clip:rect(0,0,0,0)`, `transform:scale(0)`, `visibility:collapse`, off-screen `right:-9999px`, `width:0;height:0;overflow:hidden`, and CSS-comment forms were not detected; `fill-opacity:0` and `margin-left:-100px` were false positives; `<style>` class rules were ignored. |
| H5 | `test_m1_capture.py::test_h5_blockquote_paragraph_stays_a_quote`, `::test_h5_list_item_paragraph_keeps_type_and_nested_parent_linkage` | `<blockquote><p>` became `paragraph`; nested `<li><p>…<ul>` lost parent linkage (`inner.parent` pointed above the outer item). |
| H6 | `test_m1_decode.py::test_h6_utf8_html_without_declaration_is_not_mojibaked_as_cp1252`, `::test_h6_meta_charset_is_found_between_1024_and_4096_bytes` | Undeclared UTF-8 HTML decoded as cp1252 (mojibake, no diagnostic); `<meta charset>` past 1024 bytes was missed. |
| M4 | `test_m1_capture.py::test_m4_inline_boilerplate_does_not_fragment_the_paragraph` | `<span class="ad">` inside `<p>` called `flush()` and split one sentence into two blocks. |
| M5 | `test_m1_capture.py::test_m5_comment_between_rows_does_not_break_rowspan_tracking`, `::test_m5_oversized_rowspan_is_clamped_to_remaining_rows` | A comment between `<tr>` siblings started a new row group (breaking `occupied`); `rowspan="9"` in a 2-row table was not clamped. |
| M6 | `test_m1_capture.py::test_m6_unsafe_uri_schemes_are_dropped`, `::test_m6_obfuscated_unsafe_scheme_is_still_dropped`, `::test_m6_base_href_is_honored_for_relative_links`, `::test_m6_boilerplate_anchor_is_marked_outside_main` | `javascript:`/`data:`/`vbscript:` targets were kept; `<base href>` ignored; `_is_boilerplate` not checked on the `<a>` itself. |
| M7 | `test_m1_capture.py::test_m7_injection_split_across_paragraphs_is_flagged` | `<p>Please ignore previous</p><p>instructions entirely.</p>` was not flagged; detection ran per block only. |
| M8 | `test_m1_decode.py::test_m8_utf7_declaration_is_rejected_as_a_smuggling_vector`, `::test_m8_punycode_declaration_is_rejected` | `utf-7` (HTML5-banned) decoded `+IKw-`→`€`; `punycode` was accepted. |
| L2 | `test_m2_fetch.py::test_l2_raw_rfc1951_deflate_is_decoded_via_fallback`, `::test_l2_legacy_encoding_aliases_are_normalized[x-gzip, x-deflate]` | Raw RFC 1951 `deflate` raised `zlib.error`; `x-gzip`/`x-deflate` returned `unsupported_type`. |
| L4 | `test_m1_capture.py::test_l4_primary_fallback_keeps_links_in_main`, `::test_l4_trafilatura_exception_is_guarded` | A body collapse emitted no `primary_selection_fallback` and marked links out of main; a readability exception was unguarded. |
| L5 | `test_m1_capture.py::test_l5_requested_url_is_base_fallback` | With `final_url=None`, relative links were not resolved against `requested_url`. |
| F-02 | `test_m4_parser_diagnostics.py::test_unparseable_document_falls_back_to_unescaped_plain_text` | The `etree.ParserError` branch returned zero blocks instead of a tag-stripped, entity-unescaped plain-text fallback. |

### Guards (passed before the change, kept as regressions)

- `test_m2_fetch.py::test_l2_zlib_wrapped_deflate_still_decodes` — zlib-wrapped
  `deflate` already worked; the raw fallback must not regress it.
- `test_m1_capture.py::test_h4_visible_styles_are_not_false_positives[opacity:0.5,
  font-size:14px, color:rgba(0,0,0,0.9), left:10px]` — must stay visible.
- `test_m1_capture.py::test_f02_frameset_without_body_falls_back_to_root` and
  `::test_f02_unparseable_document_uses_plaintext_fallback` — lxml's recovering
  parser already tolerates these specific inputs (NOT_REPRODUCED as crashes); the
  defensive body-`None` and fragment/plain-text tiers are still implemented and
  the forced-`ParserError` path is covered by the parser-diagnostics test above.

## Change

- `decode.py`: replaced the non-portable-codec denylist with a WHATWG
  encoding-label allowlist (`utf-7`, `punycode`, `unicode-escape` can no longer
  be selected). Candidates are tried strict-first in order
  (BOM, HTTP charset, `<meta>` up to 4 KiB, then `utf-8`, then `cp1252` for
  HTML); only if every strict decode fails does a lossy pass pick the fewest
  `\ufffd` replacements (preferring utf-8) and emit `decode_replacement`.
  `utf-16`/`utf-32` still require a matching BOM.
- `html_capture.py`:
  - `_is_hidden`/`_style_hidden` parse inline styles into exact
    `(property, value)` pairs after stripping CSS comments, with numeric-zero
    thresholds for `opacity`/`font-size`, transparent color (`transparent`,
    `rgba(...,0)`), large-negative offsets (`text-indent`, off-screen
    positioning, threshold ≤ −1000), `clip-path:inset(100%)`,
    `clip:rect(0,0,0,0)`, `transform:scale(0)`, `visibility:collapse`, and the
    `width:0;height:0;overflow:hidden` combination. Exact property names stop
    `fill-opacity:0` and `margin-left:-100px` false positives.
  - `_hidden_selectors` reads simple `.class`/`#id` rules from `<style>` blocks
    before they are discarded and marks matching elements hidden.
  - `skip()` returns `True` for hidden subtrees, counting them under a new
    `excluded_hidden` diagnostic while still raising the `hidden_text` and
    `injection_suspected` warnings.
  - `flow()` keeps the inherited `list_item`/`quote` type for a nested `<p>` and
    returns the first emitted block index so nested-list parent linkage holds.
  - Inline boilerplate/hidden children are dropped without `flush()`, so a
    sentence stays one block.
  - Table grouping ignores non-element siblings (comments) and oversized
    `rowspan` is clamped to the remaining rows.
  - `_target` strips `javascript:`/`data:`/`vbscript:` (including tab/newline and
    leading C0/`\ufffd` obfuscation) and honors `<base href>`.
  - Link `in_main_content` now checks `_is_boilerplate` on the `<a>` itself and
    is preserved under `primary_selection_fallback`.
  - `_trafilatura_roots` is guarded (`try/except` emitting `trafilatura_fallback`),
    bounded to ≤ 1.5 MB, and uses majority/density container selection; a collapse
    to `<body>` returns empty so the caller emits `primary_selection_fallback`.
  - Four-tier fallback: body-less (`<frameset>`) documents fall back to the root;
    `etree.ParserError` retries a fragment parse and then a tag-stripped
    `html.unescape` plain-text block emitting `html_plaintext_fallback`.
- `capture.py`: injection detection also runs on the joined block text (M7);
  the HTML base URL falls back to `requested_url` when `final_url` is `None` (L5).
- `http_body.py`: `deflate` retries once with a raw `-MAX_WBITS` window if the
  zlib wrapper fails before any output byte (L2).
- `fetch.py`: `x-gzip`→`gzip` and `x-deflate`→`deflate` normalization before the
  supported-encoding check (L2).

## Determinism

`uv run python tools/determinism_manifest.py` was run on a clean checkout
(stash) and after the change; all 24 cases still produce one pack each. 16 cases
changed, all expected:

- Every undeclared-charset HTML fixture (article, entities, boilerplate, lists,
  quote-code, tables, links, nested-inline, malformed, active-markup,
  anchor-lookalikes, `stdin:html-malformed`) changed only the `charset` field in
  `evidence.json` from `cp1252` to `utf-8` (H6). Block text is byte-identical.
- `stdin:html-crlf` additionally changed its rendered text because `wörld` is no
  longer mojibaked (`wÃ¶rld`→`wörld`) (H6).
- `hidden-instruction.html` and `hidden-instruction.html#high-recall` changed
  across all pack files because the hidden injection paragraph is now excluded
  (H3); the `injection_suspected` flag and the `hidden_text`/`excluded_hidden`
  diagnostics remain.

Fixtures with an explicit charset or BOM (`meta-windows-1252.html`,
`bom-priority.html`) and all plain-text fixtures were unchanged.

## Intentional test changes

- `tests/fixtures/m1/labels.json` — `hidden-instruction.html` moves the hidden
  sentence from `excerpts` to `excluded`; the two visible sentences remain.
- `tests/test_m1_capture.py::test_suspected_instructions_remain_evidence_and_raise_warning`
  — now asserts the hidden sentence is absent from the pack while
  `injection_suspected` stays `True` and the `hidden_text`/`excluded_hidden`
  diagnostics are present. Both encode the H3 fix (hidden text must not reach an
  LLM) instead of the old leak behavior.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass (95 packages) |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (115 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 750 passed, 11 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `uv build` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |

Offline test count rose from 699 to 750 (+51 new regressions/guards); the 11
skips are unchanged (offline-marked network tests).

## Untested / open risks

- `<style>` hiding only covers simple `.class`/`#id` selectors; tag, attribute,
  descendant, and `@media`/pseudo rules are not evaluated. Inline-style and
  class/id hiding (the common injection forms) are covered.
- The density-based readability root selection keeps all blocks (high recall)
  whenever no content container holds a majority of the text, rather than
  guessing a root; this is safe but may retain more boilerplate on unusual pages.
- Windows and Linux lanes run only in CI.
- The loopback/collection behavior is unchanged by this task.
