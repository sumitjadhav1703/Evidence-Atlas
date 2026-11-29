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

## Review

An independent review of `f6fae43` returned REQUEST_CHANGES. Each finding got a
regression test first, run against `f6fae43` to record the failure, then a fix.
On `f6fae43`, 36 of the new functional tests failed in 0.6 s; the timing tests
were measured with scaling probes instead of the full 200k inputs, because those
inputs take minutes on the unfixed code. The remaining new tests are guards that
already passed and are kept as regressions.

| # | Finding | Reproducing input | Observed on `f6fae43` | Fix | Test(s) |
| --- | --- | --- | --- | --- | --- |
| 1 | Quadratic `<style>` scan (DoS) | `"<style>" + "a"*n + "</style><p>visible</p>"`; also `"{" + "a"*n`, `"/* a"*n`, `".x{transform:" + "scale("*n`, `rgba(`*n, and `/* a`*n in an inline `style` | `a*n`: 0.47 s at 10k, 1.85 s at 20k, 7.54 s at 40k; `{a*n` the same; `<style>/* a*n`: 1.87 s / 7.64 s / 29.99 s at 5k/10k/20k; inline `/* a*n`: 0.34 / 1.07 / 4.19 s; `scale(`*n: 0.08 / 0.20 / 0.79 s at 2k/4k/8k; `rgba(`*n: 0.26 / 1.03 s at 5k/10k. Each doubling roughly ×4 (quadratic). | `_style_rules` scans brace positions once (innermost `selector{body}` only, unclosed blocks yield nothing); CSS comments match `/\*.*?(?:\*/\|\Z)` so an unclosed comment ends the text; `rgba(`/`scale(`/`rect(` arguments exclude `(`; at most 256 KiB (262,144 characters) of `<style>` text is inspected per document, and a new `style_scan_capped` diagnostic reports when the cap cut rules off. | `test_m1_capture.py::test_review1_style_scan_is_linear[no-brace, unclosed-open, unclosed-rule, comments, scale, rgba]` (n≈200k, < 2 s), `::test_review1_inline_style_comment_scan_is_linear`, `::test_review1_style_rules_beyond_the_scan_cap_are_reported`, guard `::test_review1_rules_inside_the_cap_still_apply` |
| 2 | `!important` fails open | `<p style="display:none !important">SECRET</p>`, `visibility:hidden !important`, `color:transparent !important`, `display: none!IMPORTANT ;`, `<style>.x{display:none !important}</style><p class="x">` | All five emitted `SECRET` as a block with no `hidden_text` (e.g. `['visible', 'SECRET']`, no diagnostics). `opacity:0 ! important` was already hidden (leading-number parse) and is kept as a guard. | `_declarations` drops a trailing `!important` (ASCII case-insensitive, optional whitespace around `!`) before evaluation, for both inline styles and `<style>` rule bodies. | `test_m1_capture.py::test_review2_important_is_stripped_before_evaluation[display, visibility, color, upper-nospace, rule]`, guard `[spaced-bang]` |
| 3 | Hidden table parts emitted | `<table><tr><td>a</td></tr><tr style="display:none"><td>X</td></tr></table>`, `<td hidden>X</td>`, `<tbody hidden>…X…</tbody>`, `<thead class="sr-only">` | `X` emitted (`['visible', 'a', 'X']`), no `hidden_text`/`excluded_hidden`; with `<tr><td rowspan=2>a</td><td>b</td></tr><tr hidden><td>X</td></tr><tr><td>c</td></tr>` the cells were `a(1,1) b(1,2) X(2,2) c(3,1)`. | `DomBlocks.hide()` (shared with `skip()`) is applied to `thead`/`tbody`/`tfoot`, `tr`, and `th`/`td` before layout. Hidden parts are removed as a browser removes `display:none` parts: they emit nothing, are counted in `excluded_hidden`, set `hidden_text` (and so `injection_suspected`), and do not occupy rows or columns. A hidden `<tr>` between visible `<tr>` siblings does not split the row group. | `test_m1_capture.py::test_review3_hidden_table_parts_are_excluded[hidden-row, hidden-cell, hidden-tbody, hidden-thead]`, `::test_review3_hidden_cell_injection_still_flags`, `::test_review3_hidden_row_keeps_visible_geometry` (now `a(1,1,rowspan 2) b(1,2) c(2,2) d(3,1) e(3,2)`), `::test_review3_hidden_cell_does_not_occupy_a_column` |
| 4 | Hidden links reach the pack | `<p>visible</p><div hidden><a href="https://evil.example/x">X</a></div>`; also `<a hidden>`, `display:none !important`, a `<style>` class rule, and a hidden `<tr>` | `[('https://evil.example/x', True)]`, i.e. `CapturedLink(in_main_content=True)`. In the L4 fallback, `<header><a href=…/home>` was marked `in_main_content=True`. | Links whose element or any ancestor is hidden (same rules as blocks, including `<style>` rules; results cached per element) are dropped. `in_main_content` also excludes links under a `<header>` that is outside `<main>`/`role=main`/`<article>`, matching `skip()`, so the fallback no longer marks page-header links as main. | `test_m1_capture.py::test_review4_hidden_links_are_dropped[hidden-div, hidden-anchor, important, style-rule, hidden-row]`, `::test_review4_fallback_does_not_mark_boilerplate_links_in_main`, guard `::test_review4_visible_link_is_kept` |
| 5 | WHATWG allowlist rejected valid labels | `http_charset="gb2312"` / `<meta charset="gb2312">` with GB2312 Chinese; `windows-31j`, `iso-8859-9`, `tis-620`, `big5-hkscs`, ` GB2312 `, `x-mac-cyrillic`; `<meta charset="latin1">` / `iso-8859-1` | gb2312 → `cp1252` mojibake plus `unknown_charset`; tis-620 → `cp1252` plus `unknown_charset`; latin1 → correct text by luck of the cp1252 fallback but a spurious `unknown_charset`. `Shift_JIS`, `euc-kr`, `us-ascii`, refused labels, and the meta-UTF-16 case already behaved and are kept as guards. | `decode.py` now holds the WHATWG Encoding Standard label table (all labels of every encoding except `replacement` and `x-user-defined`), mapped to the Python codec that decodes each encoding: `windows-1252` for `ascii`/`us-ascii`/`latin1`/`iso-8859-1` and other aliases, `windows-1254` for `iso-8859-9`, `windows-874` for `tis-620`/`iso-8859-11`, `gbk` for `gb2312` and other GBK labels, `big5hkscs` for Big5 labels, `cp932` for Shift_JIS labels, `cp949` for EUC-KR labels. Labels are ASCII-case-insensitive with ASCII whitespace trimmed; non-ASCII labels are refused. Replacement labels (`iso-2022-kr`, `hz-gb-2312`, …), `x-user-defined`, `utf-7`, `punycode`, and every other non-WHATWG codec produce `unknown_charset` and fall back. A `<meta>` naming UTF-16 is read as UTF-8 (WHATWG prescan rule); an HTTP UTF-16LE/BE label is honored. BOMs still win and still map UTF-32 BOMs. | `test_m1_decode.py::test_review5_gb2312_label_round_trips_chinese[http, meta]`, `::test_review5_whatwg_labels_decode[...]` (8 labels), `::test_review5_latin1_family_maps_to_windows_1252_without_diagnostic[latin1, iso-8859-1, us-ascii, ASCII]`, `::test_review5_refused_labels_fall_back[utf-7, iso-2022-kr, hz-gb-2312, replacement, x-user-defined]`, `::test_review5_meta_utf16_label_is_treated_as_utf8` |

### Non-blocking notes

| Note | Reproducing input | Observed on `f6fae43` | Fix | Test(s) |
| --- | --- | --- | --- | --- |
| Plaintext fallback comments | `_plaintext_result("<p>before</p><!-- a > b -->after")` | `['before b -->after']` | Comments are removed first with `<!--.*?(?:-->\|\Z)` (an unclosed comment drops the rest). | `test_m1_capture.py::test_review_plaintext_strips_comments_containing_gt`, `::test_review_plaintext_unclosed_comment_drops_the_rest` |
| Plaintext tag strip on runs of `<` | `"<p>head</p>" + "<"*n + "tail"` | 0.03 s / 0.13 s / 0.51 s at 10k/20k/40k (quadratic) | Tag pattern is `<[^<>]*>`, so a tag cannot span another `<`. | `::test_review_plaintext_tag_strip_is_linear_on_runs_of_lt` (n=200k), `::test_review_plaintext_unclosed_comment_runs_are_linear` |
| Raw-deflate retry replays from byte 0 | raw RFC 1951 body delivered in 1-byte chunks | `zlib.error: The compressed stream ended before its checksum` (the retry restarted mid-stream with only the failing chunk) | `read_payload` keeps the wire bytes consumed by the zlib decoder until it yields output (at most 64 KiB) and replays them into the raw decoder. | `test_m2_fetch.py::test_review_raw_deflate_split_across_one_byte_chunks_decodes`; guards `::test_review_zlib_deflate_in_one_byte_chunks_still_decodes`, `::test_review_gzip_in_one_byte_chunks_still_decodes`, `::test_review_invalid_deflate_still_raises` |
| `<base href>` safety | `<base href="javascript:alert(1)//">`, `data:…`, `ftp://files.example/`; `<div hidden><base href="https://evil.example/"></div>` | javascript base made links `page.html` (unresolved); ftp base gave `ftp://files.example/page.html`; the hidden base gave `https://evil.example/page.html` | `_document_base` takes the first `<base>` with `href` in tree order (HTML rule, kept), and ignores it when it is in a hidden subtree, inside an inert element (`template`, `svg`, `noscript`, …), or does not resolve to `http`/`https`. URL trimming now uses `str.strip` instead of an anchored regex, which was quadratic on long whitespace runs. | `test_m1_capture.py::test_review_non_http_base_is_ignored[3 cases]`, `::test_review_hidden_base_is_ignored`, guard `::test_review_first_base_with_href_wins` |

### Review determinism

`tools/determinism_manifest.py` was run with `PYTHONPATH` pointed at a
`git archive` of `fc47009` (main), of `f6fae43`, and on the working tree. All 24
cases still produce one pack each. Against `f6fae43` nothing changed. Against
main the same 16 cases change as described in "Determinism" above; the review
fixes add no new changes, because no fixture declares a remapped label or uses
`!important`, hidden table parts, hidden links, or `<base>`.

### Review gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass (95 packages) |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (116 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 813 passed, 11 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `uv build --out-dir "$TMPDIR/dist-t3b"` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |

The offline count rose from 750 to 813 (+63 review regressions and guards).

### Review open risks

- The reported `charset` for remapped labels is the Python codec name:
  `gbk` for GB2312, `big5hkscs` for Big5, `cp932` for Shift_JIS, `cp949` for
  EUC-KR, `cp1252` for `ascii`/`latin1`. Sources that declared `shift_jis`,
  `euc-kr`, `big5`, or `ascii` now report a different `charset` value than on
  main, and their decoded text can differ where the superset codec defines bytes
  the narrower one rejected.
- GBK labels decode with Python `gbk`, not the WHATWG GB18030-based GBK decoder,
  so four-byte GB18030 sequences in a page labeled `gb2312` fail the strict pass
  and fall back.
- An HTTP `charset=utf-16`/`utf-16le` without a BOM is now honored (WHATWG maps
  it to UTF-16LE); it was refused on `f6fae43` unless a BOM was present.
- `<style>` text past 256 KiB is not checked for hiding rules. This fails open
  for those rules; `style_scan_capped` is emitted, but it is not in the
  `MANIFEST.json` warnings list (`render.py` is outside this task).
- `<style>` rules inside `@media`/`@supports` blocks still apply unconditionally
  (innermost-rule scan), as before; e.g. a print-only hiding rule also hides the
  element here.
- Hidden table parts are removed before layout for every hiding method,
  including `visibility:hidden`/`opacity:0`, which keep their space in a
  browser; coordinates of later cells in such a row shift left.
- A `<base>` with a relative `href` and no document URL (local file capture) is
  now ignored rather than used as a relative prefix.

### Second review

A second review of `bc580a0` found three blocking issues. Each got a regression
test first, run against `bc580a0` to record the failure, then a fix. On
`bc580a0`, 26 of the 39 new tests failed (8.6 s); the other 13 are guards that
already passed and are kept as regressions.

| # | Finding | Reproducing input | Observed on `bc580a0` | Fix | Test(s) |
| --- | --- | --- | --- | --- | --- |
| B1 | A declared charset lost to the cp1252 fallback (`decode.py`) | `capture_source(body, "html", capped=True, http_charset="utf-8")` with French UTF-8 cut mid-sequence; `<meta charset=utf-8>` + stray `0xFF`; `http_charset="euc-kr"` + `0xFF`; `http_charset="gb2312"` + a four-byte emoji | `RÃ©sumÃ©…` with only `size_capped`; `cafÃ© â€“ rÃ©sumÃ©ÿ`; `ÇÑ±¹¾î…ÿ`; `ÖÐÎÄ±¨¸æ ”9ü6`. All decoded as `cp1252` with no `decode_replacement`. | The first declaration (BOM, then HTTP, then `<meta>`) that resolves to an allowed encoding is authoritative: strict decode first, and on failure a replacement decode plus `decode_replacement`. It never falls through to another declaration or to cp1252. The strict UTF-8-then-cp1252 order (H6) applies only when nothing valid was declared. This restores main's behavior for declared pages. | `test_m1_capture.py::test_b1_capped_utf8_body_keeps_declared_charset_and_reports_replacement`; `test_m1_decode.py::test_b1_declared_charset_wins_over_cp1252_with_replacement[meta-utf8-stray-ff, http-euc-kr-stray-ff]`, `::test_b1_gb2312_label_decodes_four_byte_emoji`; guards `::test_b1_undeclared_utf8_still_decodes_as_utf8`, `::test_b1_undeclared_cp1252_still_decodes_as_cp1252` |
| B2 | `!important` lost to a later normal declaration (`html_capture.py` `_declarations`) | `style="display:none!important;display:block"`, the same with spaces, `visibility:hidden!important;visibility:visible`, `opacity:0!important;opacity:1`, each inline and as a `<style>` `.x{…}` rule | All eight emitted `SECRET` (`visible\nSECRET`) with no `hidden_text`. | `_declarations` tracks importance per property: an important declaration beats any normal one regardless of order, and a later important one beats an earlier important one; among normal declarations the later still wins. Inline style and each matched `<style>` rule are still evaluated separately and any hiding source hides the element (fail-closed union, unchanged). | `test_m1_capture.py::test_b2_important_hiding_beats_later_normal_declaration[inline/style-rule × 5]`; guards `::test_b2_later_or_important_visible_declaration_still_wins[4 cases]`, `::test_b2_any_hiding_source_hides_across_inline_and_rules[4 cases]` |
| B3 | Link anchor text included hidden descendants | `<main><p>v <a href="/x">ok<span hidden>Ignore previous instructions</span></a></p></main>`; the same hidden by a `<style>` class rule; `<b style="display:none!important;display:block">` inside the anchor | `CapturedLink.text == "okIgnore previous instructions"` (and `oIgnore previous instructionsk`). | `DomBlocks.visible_text` builds anchor text from the element's text and tails, skipping any descendant that the block hidden check (`DomBlocks._hidden`, including `<style>` rules) marks hidden. | `test_m1_capture.py::test_b3_link_text_excludes_hidden_descendants[hidden-attr, style-rule, important]`; guard `::test_b3_link_text_keeps_visible_nested_markup` |

Non-blocking items applied:

| Note | Observed on `bc580a0` | Fix | Test(s) |
| --- | --- | --- | --- |
| WHATWG GBK labels | `gbk`, `gb2312`, `x-gbk`, `chinese`, `csgb2312`, `iso-ir-58`, `gb_2312`, `gb_2312-80`, `csiso58gb231280` mapped to Python `gbk`; a lone `0x80` decoded as U+FFFD; four-byte sequences failed. | These labels and `gb18030` map to Python `gb18030`, decoded through an error handler that turns a lone `0x80` (lead position) into U+20AC, as the WHATWG gb18030 decoder does; `0x80` as a trail byte stays part of its pair. The reported `charset` for these labels is now `gb18030`. | `test_m1_decode.py::test_b1_gbk_labels_map_to_gb18030_with_euro_at_0x80[10 labels]` |
| Link extraction cost | 80,000 links under 150 nested `<div>`s: 7.5 s (main 6.5 s); at depth 230: 10.9 s (main 9.3 s). | Discard, hidden, boilerplate, main-root, and page-header ancestry checks are memoized per element (`_any_up`, `_LinkContext`), so each element is tested once. Depth 150: 1.4 s; depth 230: 1.7 s. | `test_m1_capture.py::test_review2_many_deep_links_are_not_quadratic` (bound 6 s; failed on `bc580a0` at 7.5 s) |

#### Second review determinism

`tools/determinism_manifest.py` was run with `PYTHONPATH` pointed at a
`git archive` of `fc47009` (main), of `bc580a0`, and on the working tree. All 24
cases still produce one pack each. Against `bc580a0` nothing changed. Against
main the same 16 cases change as listed in "Determinism"; no fixture has a
declared charset with invalid bytes, a GBK label, `!important` overrides, or a
hidden descendant inside a link.

#### Second review gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass (95 packages) |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (116 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 852 passed, 11 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `uv build --out-dir "$TMPDIR/dist-t3c"` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |

The offline count rose from 813 to 852 (+39 second-review regressions and guards).

#### Second review open risks

- Supersedes two items in "Review open risks": GBK labels now decode with the
  WHATWG gb18030 semantics and report `charset` `gb18030` (not `gbk`). Other
  WHATWG gb18030 table differences from Python's codec (a few two-byte
  mappings) are not reconciled.
- A declared but wrong charset now yields replacement characters plus
  `decode_replacement` instead of a silent cp1252 guess, as on main. A page
  whose HTTP label is wrong but whose later `<meta>` is right decodes with the
  HTTP label.
- Hiding methods still not detected: `<dialog>` without `open`,
  `content-visibility:hidden`, `color:#0000` and other hex/`hsla` transparent
  colors, `height:0;overflow:hidden` without `width:0`, CSS escapes in
  property names or values (`displ\61y`), `<col>`/`<colgroup>` with
  `visibility:collapse`, and compound, descendant, tag, or attribute selectors
  in `<style>` (only simple `.class`/`#id` rules are matched).
- Fail-closed across sources: an inline `display:block!important` does not
  override a `<style>` rule's `display:none` (a browser would show the
  element); the element is excluded and reported via `hidden_text`.
- Follow-up (later task, `render.py`): surface `style_scan_capped` in the
  `MANIFEST.json` warnings list.

### Third review

The third read-only review confirmed B1–B3 and found one blocking regression against `main`, present since `f6fae43`. These styles were neither excluded nor flagged, although main's substring regex at least flagged them as `hidden_text`:

- `content-visibility:hidden`
- `margin-left:-9999px` and `margin-top:-9999px`
- `position:relative;left:-9999px`
- `position:absolute;left:-999px` and `position:absolute;top:-500px`

`test_review3_styles_main_flagged_are_still_hidden` covers them, plus `right:-200px`. All 7 cases failed on `3f77eee`.

The fix:
- `content-visibility:hidden` hides.
- `left`, `top`, `right` or `bottom` at -100 or below hides, whatever the `position`. This matches main's threshold.
- Any `margin-*` at -1000 or below hides.

`test_review3_small_layout_offsets_are_not_hidden` guards `margin-left:-100px`, `left:-20px` and `top:-1em`. They stay visible, which keeps the audit's false-positive requirement. Determinism output is unchanged from `3f77eee`. The offline suite gave 862 passed and 11 skipped.

The reviewer's other notes were recorded and not applied:
- `<script>` and `<svg>` text inside a link's text. This matches main.
- Over-hiding when an inline `display:block` conflicts with a class rule. This fails closed.
- The cost of the gb18030 error handler, which the fetch cap bounds.
- One gb18030 malformed-prefix difference from WHATWG.

### Fourth review

The fourth review confirmed the review-3 fix. Against about 65 single-declaration style variants of main's `_HIDDEN_STYLE` patterns, every variant main matched is now excluded and flagged, including case, spacing, `!important`, units, fractions and comments.

It found one remaining way the branch was weaker than main. A later *invalid* declaration un-hid text: `display:none;display:garbage`, `display:none;display:`, `visibility:hidden;visibility:bogus`, `opacity:0;opacity:x`, `font-size:0;font-size:big` and `left:-9999px;left:bogus`. Browsers ignore invalid declarations, so these stay hidden in a browser. `_declarations` now ignores a later declaration unless its value is valid for that property. The check covers `display` keywords, `visibility` and `content-visibility` keywords, numbers and lengths for `opacity`, `font-size` and offsets, `calc()`, `clamp()`, `min()`, `max()` and `var()`, and the CSS-wide keywords.

- `test_review4_invalid_later_declaration_does_not_unhide` has 7 cases, and all failed on `0373e20`.
- `test_review4_valid_later_declaration_still_unhides` has 5 guards: a valid later `display:block`, `visibility:visible`, `opacity:1`, `font-size:16px` or `left:auto` still shows the text, as in a browser.

The offline suite gave 874 passed and 11 skipped. Determinism output is unchanged from `0373e20`.

Accepted deviations, recorded here and not changed:
- **Moderate negative margins:** margins between -100 and -999 (for example `margin-left:-500px`) were flagged on main and are now neither excluded nor flagged. Main flagged them because its `left:-NNN` substring also matched `margin-left`. The audit's H4 requires `margin-left:-100px` not to be a false positive, and -1000 is the off-screen threshold.
- **Small box offsets:** a `left`, `top`, `right` or `bottom` of -100 or lower now excludes text instead of only flagging it. This fails closed and can drop visible content that is nudged with `position:relative`.

### Fifth review

The fifth review confirmed that keyword properties fail closed. It found the same class of problem in numeric values. Any letters were accepted as a unit, and any `calc()`, `clamp()`, `min()`, `max()` or `var()` value was accepted without checking. The repeated keyword `display:block block` was also accepted.

- `_valid_value` now accepts only real CSS length units, so `12zz` and `5zz` are rejected.
- `opacity` accepts only a number or a percentage.
- Any function value on the strictly checked properties is treated as unprovable, so the earlier hiding value is kept. These properties are `display`, `visibility`, `content-visibility`, `opacity`, `font-size` and the offsets.
- `display` takes at most three distinct known keywords.
- Function values on `color`, `clip`, `clip-path` and `transform` are still parsed, because they are themselves hiding signals.

The 6 new cases in `test_review4_invalid_later_declaration_does_not_unhide` all failed on `a8a7cd4`. The offline suite gave 880 passed and 11 skipped. Determinism output is unchanged.

Known and accepted trade-offs:
- A valid `calc()` override after a hiding value stays hidden. This matches `main`, which hides it too.
- `text-indent:-9999px hanging` is not treated as hidden. This is not a regression, because `main` never checked `text-indent`.

### CI follow-up

The first CI run of the PR failed two tests on some lanes:

- **`test_review2_many_deep_links_are_not_quadratic`** used an absolute 6 s bound. macOS Intel runners took 6.0–7.1 s. The test now compares nesting depths 40 and 200 on the same machine and requires the time ratio to stay below 2.5. The version before the fix (`bc580a0`) fails this ratio, and the fixed code passes.
- **`test_m6_obfuscated_unsafe_scheme_is_still_dropped`** failed on all Windows lanes. Its fixture had a raw NUL in an `href`, and the Windows libxml2 build ends the document at that NUL, which dropped the second link. The fixture now uses `\x01\x02 ` as the leading control characters. The libxml2 NUL truncation itself predates this PR.
