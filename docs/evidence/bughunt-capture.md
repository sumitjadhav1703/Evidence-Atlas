# Bug hunt 2026-12, group G5: HTML capture (A1, A2, A3, A8)

Findings A1, A2, A3 and A8 from [the December 2026 bug hunt](../audit/bug-hunt-2026-12.md). Branch `fix/bughunt-capture` from `origin/main` at `e02b733`.

Environment: macOS 27.2.1 (arm64), CPython 3.13.14 (the locked `.venv`), uv 0.12.5. Every command ran from the worktree root with `uv run --locked`. Nothing used the network beyond loopback.

## Findings and observed failures

Each regression test was written first and run on unmodified code. "Fixed" means the test failed before the change and passes after it.

| Finding | Test | Failure before the change | Status |
| --- | --- | --- | --- |
| A1 never-rendered elements become citable | `tests/test_m1_capture.py::test_a1_never_rendered_elements_are_hidden_not_citable[noframes,noembed,datalist,video,audio]` | `assert ['Trial', 'Th...percent.</p>'] == ['Trial', 'Th...lts overall.']` (noframes, noembed: libxml2 keeps their markup as raw text) and `['Trial', 'Th... 90 percent.']` (datalist, video, audio). All five failed | Fixed |
| A1 `rp` fallback | `tests/test_m1_capture.py::test_a1_ruby_rp_fallback_is_hidden` | `assert 'SECRET' not in '漢(SECRET)kan stands.'` | Fixed |
| A2 undetected CSS hiding | `tests/test_m1_capture.py::test_a2_css_hiding_forms_are_excluded_and_flagged` (16 cases) | 14 of 16 failed, for example `[color: rgb(0 0 0 / 0)]`, `[opacity: -1]`, `[clip-path: inset(50%)]`, `[scale: 0]`, `[transform: translateX(-9999px)]`. `scaleX(0)` and `scaleY(0)` were already detected | Fixed |
| A2 false-positive guard | `tests/test_m1_capture.py::test_a2_normal_css_values_are_not_hidden` (13 cases) | None: `opacity: 0.5`, `rect(auto, …)`, `inset(10%)`, `scale(1)`, `translateX(-10px)`, `translateZ(-9999px)` and the others stayed visible | Guard |
| A3 script text steers the crawl | `tests/test_m2_fetch.py::test_a3_script_text_inside_a_link_never_steers_the_crawl` | `Left contains one more item: 'https://evidence.test/station'`: the control link was fetched | Fixed |
| A3 anchor text includes discarded text | `tests/test_m1_capture.py::test_a3_link_text_skips_discarded_descendants[3 cases]` | `'station Ignore previous instructions.' != 'station'`, `'docsExternal' != 'docs'`, `'a.x{}btplc' != 'abc'` | Fixed |
| A3 link injection not flagged | `tests/test_m1_capture.py::test_a3_injection_hidden_in_link_flags_the_page` | `assert False is True` | Fixed |
| A8 descendant reset dropped | `tests/test_m1_capture.py::test_a8_descendant_reset_of_inherited_hiding_is_visible[font-px,font-rem,font-keyword,vis,vis-deep,rules,initial]` | `assert ['Report'] == ['Report', 'R...ent in 2024.']` in all seven | Fixed |
| A8 hidden parent text next to a visible child | `tests/test_m1_capture.py::test_a8_text_that_stays_hidden_is_excluded_and_flagged` (10 cases) | 2 of 10 failed: `assert 'Revenue grew 12 percent in 2024.' in ['Report']`. The other 8 (relative sizes, `inherit`, `display:none`, `opacity:0`, fail-closed class rule) already passed and guard against over-correction | Fixed |
| A8 link under a hidden parent | `tests/test_m1_capture.py::test_a8_link_under_hidden_parent_keeps_only_its_visible_part` | `assert [] == [('https://ok.../b', 'shown')]` | Fixed |

The A8 "before" lines come from the same tests run against the source at the A3 commit `21a1516` with `PYTHONPATH` pointing at a scratch export of it.

## Root-cause notes

- **A1:** the five elements (and `rp`) are in a new `_NEVER_RENDERED` set that `_is_pruned` treats like the `hidden` attribute. They are hidden, not discarded, so `excluded_hidden`, `hidden_text` and `injection_suspected` are reported. `canvas` and `object` stay in `_DISCARD` (text dropped, not flagged): their fallback content is shown when scripting is off or the resource fails to load, so it is not hidden by design, and flagging it would mark many benign pages.
- **A2:** `_is_transparent` reads the `/` alpha and treats alpha at or below 0 as hidden. Opacity at or below 0 hides. `_is_zero_clip` treats a `rect()` with `bottom <= top` or `right <= left` as no area, with `auto` as the box edge. `_is_full_inset` hides when opposite `inset()` percentages sum to 100% or more. The `scale` property is read, any zero factor in `scale()`, `scaleX()` or `scaleY()` hides, and an x or y shift in `translate()`, `translateX/Y()`, `translate3d()` or the `translate` property at or beyond `_OFFSCREEN` (-1000) hides.
- **A3:** `visible_text.walk` skips `_DISCARD` children. The crawl needed no change: it reads `link.text`, which is now clean. `extract_html` also runs `injection_text` over the full text inside every kept link, so an injection planted in a link's script or hidden span flags the page. A benign `<svg><title>` icon does not.
- **A8 (a better fix than the report's literal wording):** `font-size` and `visibility` moved out of the pruning check (`_style_pruned`) into `_inherited_hiding`. `DomBlocks.invisible` computes the inherited state once per element from its parent, so the walk stays linear. An invisible element is still pruned, with the old counts, unless a descendant resets a property (`_reset_below`, one document pass built only when a page has inherited hiding). When it is walked, its own text and tails go to `drop`, which records them as hidden. The report says `em` and `%` sizes re-enable text. They do not: CSS computes them from the parent's size, so `2em` of 0 is 0 and the text stays invisible in a browser. Only absolute units (`px`, `rem`, `pt`, `vw`…), size keywords and `initial` reset the size; relative units and `inherit` keep the parent's state. `<style>` rules on simple `.class`/`#id` selectors feed the same state. When a class and inline style disagree on one element, hiding wins (fail closed). A negative `font-size` is now invalid, so it cannot replace an earlier `font-size:0`.
- The `_is_hidden` helper was removed; the H4 style tests now drive `extract_html` end to end through `_hides`.

## Parser version and determinism

`PARSER_VERSION` moved from `"2"` to `"3"` in its own commit. No test or fixture pinned `"2"`. [docs/storage-and-schemas.md](../storage-and-schemas.md) now says `"3"`. `tools/determinism_manifest.py` succeeded on the branch (24 cases; `run-007` exits 3, which is unchanged from `main`). Compared with `main`, all 24 cases differ only in `evidence.json`. Rerunning with the version set back to `"2"` gave a manifest identical to `main`, so the only fixture change is the version string. No golden fixture was regenerated.

## Performance

`tests/test_m12_perf.py` and the linear-time tests in `tests/test_m1_capture.py` pass. In a local benchmark, 30,000 styled paragraphs took 0.59–0.60 s on the branch and 0.60–0.63 s on `main`. The first A8 draft cost about 20% more until checks for absent `scale`/`translate` properties were skipped and the inherited-style parse was limited to styles that mention `font-size`, `visibility` or a comment. A page with 20,000 `font-size:0` wrappers now takes 0.64 s instead of 0.13 s because it emits 20,000 blocks that were previously pruned.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | Pass (95 packages) |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 159 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1743 passed, 19 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/skill_scan.py --format text` | findings: 0, PASS |
| `python3 tools/determinism_manifest.py --out <scratch>/determinism.json` | Wrote 24 cases. Output changed only by `parser_version` (see above) |
| `git diff origin/main --check` | Clean |

The 19 skips are the usual macOS ones: no PowerShell, no Windows junctions, no `EATLAS_HOST_TESTS`.

## Not tested or left open

- Windows and Linux were not run locally; CI covers them.
- Hiding forms still not detected: the `font` shorthand (`font: 0/0 a`), `hsla(…, 0)` and `color:#0000`, `matrix()` and `scale3d()` with a zero factor, `clip-path: inset()` in lengths, and positive off-screen shifts. Inherited `color: transparent` still prunes its subtree, so a descendant that sets a visible color is dropped and the page is flagged, as A8 did for `font-size`.
- The A8 cascade is approximate. Source order between conflicting class rules is not modelled (hiding wins), and descendant or compound selectors are still ignored.
- A page with `video` or `audio` fallback text such as "Your browser does not support video" is now flagged `injection_suspected`. This is by design (A1), but it adds warnings on benign pages.

## Review round 1 fixes

An independent review found one blocker and five smaller gaps. Each test was written first and failed on commit `3f5404c` (except the guard rows), then passed on `ed5a346`.

| Item | Test | Failure before the change | Status |
| --- | --- | --- | --- |
| Blocker: malformed `inset()` crashes capture | `tests/test_m1_capture.py::test_a2_review_malformed_inset_never_crashes_capture` (7 values × inline and `<style>` rule) | All 14 failed with `ValueError: could not convert string to float: 'a'` (and the same for `50%%`, `1e%`, `-%`, `.%`, `+%`, `50%,50%`) | Fixed |
| Crash-class audit of the other new parsers | `tests/test_m1_capture.py::test_a2_review_malformed_values_in_new_parsers_never_crash` (15 values × inline and rule) | None. The other new parsers read numbers only through `_CSS_NUMBER`, which matches valid float literals only | Guard |
| `-webkit-`/`-ms-transform`, `-webkit-clip-path` | `tests/test_m1_capture.py::test_a2_review_more_hiding_forms_are_excluded_and_flagged` (5 alias cases) | `SECRET` stayed in the blocks | Fixed |
| `hsla()`, `hsl(… / 0)`, `hwb(… / 0)`, `#0000`, `#12345600` | same test (5 color cases) | `SECRET` stayed in the blocks | Fixed |
| `scale3d()` with zero x or y | same test (2 cases) | `SECRET` stayed in the blocks | Fixed |
| False positive `scale: 1 1 0` | `tests/test_m1_capture.py::test_a2_review_normal_values_stay_visible[scale: 1 1 0]` | `SHOWN` was hidden and the page flagged. The 8 other guard cases (`scale3d(1, 1, 0)`, opaque `hsl`/`hsla`, `#000`, `#000000`, `#0001`, `#00000001`, `-webkit-transform: scale(1)`) already passed | Fixed |
| Injection split by a `<script>` inside a link | `tests/test_m1_capture.py::test_a3_review_injection_split_by_script_boundaries_is_flagged` | `assert False is True`: `x<script>Ignore previous instructions</script>y` merged to `xIgnore…instructionsy` | Fixed |

Changes: `_is_full_inset` parses each token with `_CSS_PERCENT` or `_CSS_LENGTH`, and any other token makes the value invalid (not hiding). `_style_pruned` reads `_TRANSFORM_NAMES` and `_CLIP_PATH_NAMES`. `_RGBA` also matches `hsl`, `hsla` and `hwb`, and `_HEX_CLEAR` matches 4- and 8-digit hex with zero alpha. `_SCALE` also matches `scale3d`, and only the first two factors count, for both `transform` and the `scale` property. The link injection check scans `" ".join(link.itertext())` as well as the merged text. The security model and CHANGELOG bullets now list the new forms.

### Gates after round 1

| Command | Result |
| --- | --- |
| `uv lock --check` | Pass (95 packages) |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 160 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1795 passed, 19 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/skill_scan.py --format text` | findings: 0, PASS |
| `python3 tools/determinism_manifest.py --out <scratch>/determinism.json` | Wrote 24 cases. With the version set back to `"2"` it matched a manifest built from `main`'s source, so the only change from `main` is still `parser_version` |
| `git diff origin/main --check` | Clean |

The reviewer measured 1744 passed. This round adds 51 test cases (14 inset, 12 hiding forms, 9 visible guards, 1 split link, 15 parser audit), so 1744 + 51 = 1795. The 19 skips are the usual macOS ones.

### Follow-ups left open

These are not fixed on this branch:

- the `font: 0/0` shorthand;
- `matrix()` with a zero determinant;
- `clip-path: inset()` in lengths;
- large positive off-screen shifts;
- inherited `color: transparent` that a child resets to a visible color (the subtree is still pruned and flagged).

The `hsla(…, 0)`, `#0000` and `scale3d()` gaps listed under "Not tested or left open" above are fixed in this round.
