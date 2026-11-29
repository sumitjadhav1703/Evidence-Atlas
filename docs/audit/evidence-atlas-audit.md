# **Evidence-Atlas — Complete Line-by-Line Code Audit**

**Repository:** [https\://github.com/sumitjadhav1703/Evidence-Atlas](https://github.com/sumitjadhav1703/Evidence-Atlas)  
**Audit Scope:** Full line-by-line review of all 26 files in `src/evidence_atlas/` (5,593 lines), 3 JSON schemas in schemas/ (740 lines), 13 files in `plugins/evidence-atlas/`, 3 marketplace manifests \+ `pyproject.toml`, 9 files in tools/ (2,118 lines), 3 files in .github/ (344 lines), 10 Python scripts in `bench/` (2,855 lines), and 27+ test modules in `tests/`.

# **1\. Executive Verdict & Severity Summary**

**Critique-First Verdict:** Evidence Atlas shows strong baseline security engineering in its core SSRF/DNS-rebinding defenses (netguard.py), bounded decompression (`http_body.py`), and SHA-pinned GitHub Actions (`ci.yml`, `release.yml`). However, the audit uncovered 1 Critical silent citation-verification bypass, 21 High-severity bugs/security flaws/logic errors across crawling, HTML capture, citation checking, CLI output, CI/release pipelines, security scanning, and benchmarks, plus **28 Medium** and **17 Low** issues (**67 verified findings total**). Most urgently, an unclosed \<\!-- in a report silently disables verification for the rest of the document, hidden HTML text is still extracted into LLM-consumable evidence packs, robots.txt parsing leaks rules across User-agent groups, and hardcoded "0.1.0" strings will break CI and PyPI publishing on the next release.

| Severity | Count | Highest-Impact Failure Modes |
| :---- | :---- | :---- |
| Critical | 1 | Unclosed `<!--` in `check.py` masks the entire remainder of the report, causing silent verification bypass |
| High | 21 | `robots.txt` group bleed; `seeds-only` redirect escape; hidden HTML text extracted; CSS/zero-width injection bypasses; UTF-8 HTML mojibaked as `cp1252`; `<blockquote><p>` misclassified; backtick/punctuation bugs in `check.py`; cross-page defanging bypass in `paging.py`; `staging_parent`/TOCTOU in `pack.py`/`storage.py`; `export` pipe bug in `cli.py`; `uninstall`/`doctor --fix` dead-end; hardcoded `0.1.0` breaking releases; unhashed release build isolation; `skill_scan.py` bypasses; `bench/research.py` token leakage & `make_corpus.py` missing boilerplate labels; missing `http_body.py` tests |
| Medium | 28 | `robots.txt` \>500 KiB & 4xx deferrals; stale `Retry-After`/`429` cache; `redirect_lookup` empty-body bug; inline boilerplate splitting; table/link extraction bugs; non-WHATWG codecs (`utf-7`, `punycode`); split-block injection; fuzzy budget exhaustion; `render.py`/`pack.py`/`models.py` gaps; CLI `--max-bytes`/`_errors()`/exit-code bugs; `uninstall`/`setup`/`doctor` edge cases; `seeds.schema.json` drift; exact-pinned `pyproject.toml`; `tools/` & `bench/` runtime/logic bugs |
| Low | 17 | `192.88.99.0/24` & resolver leak; raw `deflate` rejection; staging race; `_trafilatura_roots` LCA; `base_url` fallback; `\r`\-only line numbers; `docx_export` omitted metadata; `run.sh`/`run.ps1` edge cases; unbounded `eatlas check`; `collect --out` mismatch; `skill_scan` `eval` false positive; `tools/`/`bench/` minor edge cases |

**Verified Clean Files:** `src/evidence_atlas/errors.py`, `tools/audit-exceptions.json`, and GitHub Actions SHA-pinning / least-privilege permissions / zero `${{ ... }}` script injection in `.github/workflows/ci.yml`, `.github/workflows/release.yml`, and `.github/dependabot.yml`.

# **2\. Critical Finding (1)**

## **C1. Unclosed `<!--` masks the entire remainder of a report (Silent Verification Bypass)**

* **Location:** `src/evidence_atlas/check.py:73-76` (`_literal_ranges`)  
* **Category:** Bug / Logic Flaw  
* **Code:** `if kind == "comment": close = report.find("-->", end); covered_until = close + 3 if close >= 0 else len(report); yield start, covered_until, "\0"`  
* **Impact & Failure Scenario:** `_mask_literals()` runs before quote parsing. If a report contains an unclosed `<!--`—even legitimately inside a verbatim quote like `"HTML comments start with <!--"`—`covered_until` becomes `len(report)`, overwriting every subsequent quote and citation with `\0`. If at least one earlier citation passed, `verify_report()` returns `{"status": "verified"}` while completely skipping fabricated quotes and invalid anchors in the rest of the report.  
* **Fix:** Only mask `<!-- ... -->` when a matching `-->` actually exists (or bound comment masking to the current block boundary per CommonMark inline HTML rules).

# **3\. High-Severity Findings (21)**

## **A. Core Crawling, Security, Capture & Citation Checking**

### **H1. `robots.txt` group bleed on `User-agent` tokens containing digits, slashes, dots, or spaces**

* **Location:** `src/evidence_atlas/robots.py:101-121` (`parse_robots`)  
* **Category:** Logic Flaw / Security Risk  
* **Impact:** `_USER_AGENT` is `r"[A-Za-z_-]+|\*"`. Because `_USER_AGENT.fullmatch(value)` is inside `if directive == "user-agent" and ...`, any real-world `User-agent:` line with digits/slashes/spaces (e.g., `MJ12bot`, `360Spider`, `Baiduspider/2.0`, `GPTBot/1.0`, `AhrefsBot/7.0`) is skipped completely, so `group` is never reset after `saw_rule`. Subsequent `Disallow`/`Allow` directives for that other bot leak into `rules["*"]` (or `rules["evidenceatlas"]`), causing either false site-wide blocking or policy bypasses that crawl disallowed paths.  
* **Fix:** Reset `group = set(); saw_rule = False` on every `directive == "user-agent"` when `saw_rule` is `True`, *before* validating `_USER_AGENT.fullmatch(value)`.

### **H2. `seeds-only` scope silently degrades to `same-domain` on redirects**

* **Location:** `src/evidence_atlas/frontier.py:133-136` (`SeedScope.admits`), `src/evidence_atlas/crawl.py:426-429` (`_fetch_wave`)  
* **Category:** Logic Flaw / Security Risk  
* **Impact:** `SeedScope.admits` only branches on `self.mode == "same-origin"` and falls through to `_domain(url) in self.domains` for all other modes, including `"seeds-only"`. Because `_fetch_wave` passes `crawl.scope.admits` as `page_scope` for depth-0 seeds, a `301`/`302` redirect from a seed URL can traverse to any host/subdomain on the same registrable domain instead of enforcing `"seeds-only"`.  
* **Fix:** Handle `"seeds-only"` explicitly in `SeedScope.__init__` and `SeedScope.admits` (restricting to `url in self.seed_urls` or at most `origin_key(url) in self.origins`).

### **H3. Hidden HTML text is flagged but still extracted into evidence blocks**

* **Location:** `src/evidence_atlas/html_capture.py:221-233` (`DomBlocks.skip`)  
* **Category:** Security Risk / Logic Flaw  
* **Impact:** When `_is_hidden(node)` is `True`, `skip()` sets `self.hidden = True` but does **not** return `True`. Text inside `hidden`, `aria-hidden="true"`, `display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, or off-screen elements is still emitted into `evidence.json`, `evidence.md`, and `sources/S*.md`, allowing prompt-injection instructions or fabricated facts to enter LLM-consumable evidence packs.  
* **Fix:** Return `True` (and increment an `excluded_hidden` counter) when `_is_hidden(node)` is `True`, excluding hidden text by default.

### **H4. Inline-only CSS hiding regex is easily bypassed and has false positives**

* **Location:** `src/evidence_atlas/html_capture.py:74-80, 110-116` (`_HIDDEN_STYLE`, `_is_hidden`)  
* **Category:** Security Risk  
* **Impact:** `<style>` blocks are discarded in `_DISCARD`, so class-based hiding outside `hidden`/`sr-only`/`visually-hidden` is missed. Even inline `style` checks miss `opacity:0.0`, `opacity:.0`, `font-size:0.0px`, `color:transparent`, `rgba(0,0,0,0)`, `text-indent:-9999px`, `clip-path:inset(100%)`, `clip:rect(0,0,0,0)`, `width:0;height:0;overflow:hidden`, `transform:scale(0)`, `right:-9999px`/`bottom:-9999px`, `visibility:collapse`, and CSS comments (`display:/*x*/none`). Meanwhile, missing property-name boundaries cause false positives on `fill-opacity:0` and `margin-left:-100px`.  
* **Fix:** Strip CSS comments, parse inline declarations into `(property, value)` pairs, use numeric thresholds for `opacity`/`font-size`, add the missing CSS hiding properties, and inspect `<style>` rules before discarding.

### **H5. `<blockquote><p>` and `<li><p>` lose block type and parent linkage**

* **Location:** `src/evidence_atlas/html_capture.py:251-286` (`DomBlocks.flow`)  
* **Category:** Bug / Logic Flaw  
* **Impact:** `flow()` passes `child_type="quote"` or `"list_item"` as `inherited`, but line 251 (`block_type = _BLOCKS.get(node.tag, inherited)`) immediately overrides `inherited` because `"p"` is in `_BLOCKS`. Standard HTML5 `<blockquote><p>...</p></blockquote>` is always misclassified as `paragraph`, and `<li><p>Item</p><ul><li>Sub</li></ul></li>` leaves `first = None` on the `<li>`, severing parent linkage for nested lists.  
* **Fix:** Preserve `inherited` when `node.tag == "p"` and `inherited in {"list_item", "quote"}`, and propagate the first emitted child block index back to `first`.

### **H6. UTF-8 HTML without an early `<meta charset>` defaults to `cp1252` and is silently mojibaked**

* **Location:** `src/evidence_atlas/decode.py:34-40` (`decode`)  
* **Category:** Bug  
* **Impact:** UTF-8 HTML lacking a BOM, HTTP `charset=`, or `<meta charset>` within the first 1,024 bytes falls through to `cp1252`. Because `cp1252` maps 251 of 256 byte values, valid UTF-8 characters (`—`, `"`, `"`, `é`, CJK) are silently corrupted (`â€"`, `Ã©`) without triggering `decode_replacement`.  
* **Fix:** Attempt strict `utf-8` decoding before falling back to `cp1252`, and scan up to 4–8 KiB (or `</head>`) for `<meta charset>`.

### **H7. `normalize_text()` retains zero-width and invisible Unicode format characters**

* **Location:** `src/evidence_atlas/anchors.py:29-38` (`normalize_text`, `injection_text`)  
* **Category:** Security Risk / Bug  
* **Impact:** `NFKC` preserves Unicode `Cf` format characters (`​`, `‌`, `‍`, `­`, `﻿`, bidi controls). As a result, `injection_text("Ig​nore previous instructions")` returns `False` (security bypass), and pages using `&shy;` (`­`) or `​` for line-wrapping cause false `quote_mismatch` failures in `check.py`.  
* **Fix:** Strip Unicode `Cf` characters (`unicodedata.category(ch) == "Cf"`) inside `normalize_text()`.

### **H8. Unpaired backticks inside two separate quotes merge into a false inline code span**

* **Location:** `src/evidence_atlas/check.py:61-63, 80-90` (`_literal_ranges`)  
* **Category:** Bug / Logic Flaw  
* **Impact:** Backtick pairing runs before quote parsing. Two quotes in the same paragraph each containing a single backtick (e.g., `"backtick`  here" \[S1\#B1\] and "second  `here" [S1#B2]`) pair across quote boundaries, masking `[S1#B1]` and fusing both quotes into a broken `quote_mismatch`.  
* **Fix:** Tokenize quotes and inline code in a single left-to-right pass or use `markdown_it`'s inline token parser.

### **H9. Trailing punctuation or parentheses between a quote and its anchor breaks linkage**

* **Location:** `src/evidence_atlas/check.py:116-121` (`_references`)  
* **Category:** Logic Flaw  
* **Impact:** `prose[previous_end : item.start()].strip()` requires strictly whitespace between a closing quote and `[S#B]`. Common styles like `"Verbatim quote". [S1#B1]`, `"Verbatim quote", [S1#B1]`, or `"Verbatim quote" ([S1#B1])` clear `pending`, falsely flagging the quote as `not_found`.  
* **Fix:** Permit trivial intervening punctuation (`re.fullmatch(r"[\s.,;:()—–-]*", ...)`) between a closing quote and its following citation anchor.

### **H10. Per-slice escaping in `paging.py` allows cross-page defanging bypass and breaks binary search monotonicity**

* **Location:** `src/evidence_atlas/paging.py:104-113` (`read_page`)  
* **Category:** Security Risk / Logic Flaw  
* **Impact:** `escape_markdown(piece)` is applied to each sliced page chunk independently instead of the full block text. If an anchor lookalike `[S1#B1]` or URL `https://evil.com` / `www.evil.com` spans a page boundary, neither slice matches `_MARKDOWN`'s defanging patterns, bypassing defanging upon reassembly. Furthermore, splitting across `www.` or `://` changes escaped byte length non-monotonically, violating the binary search invariant in lines 104–111.  
* **Fix:** Escape the block cleanly (or defang boundary-crossing tokens before slicing) and ensure monotonic slice sizing.

## **B. Storage, CLI & Lifecycle**

### **H11. Unvalidated `staging_parent` symlink risk in `pack.py` and TOCTOU / missing dir `fsync` in `storage.py`**

* **Location:** `src/evidence_atlas/pack.py:72, 77-79` (`create`), `src/evidence_atlas/storage.py:70-84` (`atomic_write`)  
* **Category:** Security Risk / Durability  
* **Impact:** `pack.create()` passes `staging_parent` directly to `TemporaryDirectory(dir=...)` without validating it via `directory_path(staging_parent)` against symlinks/reparse points. In `storage.atomic_write()`, `directory_path(path.parent)` and `file_exists(path)` (lines 80–81) are checked before `replace_path(staged, path)` (line 82), leaving a check-then-replace TOCTOU window; `atomic_write` also never `fsync`s `path.parent` after `os.replace`.  
* **Fix:** Validate `staging_parent` with `directory_path(staging_parent)` in `pack.create()`; document/harden directory handle operations and `fsync` the parent directory on POSIX after `os.replace`.

### **H12. Piping or redirecting `eatlas export --to md` / `--to json` emits JSON metadata instead of exported content**

* **Location:** `src/evidence_atlas/cli.py:56-57, 620-645` (`_as_json`, `export`)  
* **Category:** Bug  
* **Impact:** `_as_json(machine)` returns `True` whenever `not sys.stdout.isatty()`. Running `eatlas export RUN --to md > report.md` or `eatlas export RUN --to json | jq .` triggers `as_json = True`, writing `{"path": ".../evidence.md"}` into `report.md` (and mutating `RUN/evidence.md` as a side effect) instead of outputting the exported Markdown or JSON.  
* **Fix:** In `export`, only switch to JSON metadata output when `machine` (`--json`) is explicitly passed, not via `not sys.stdout.isatty()`.

### **H13. Unrecoverable dead-end between `eatlas uninstall` and `eatlas doctor --fix` on unknown manifest entries**

* **Location:** `src/evidence_atlas/uninstall.py:146-151` (`_plan_skills`), `src/evidence_atlas/doctor.py:289-300` (`_skills`)  
* **Category:** Logic Flaw  
* **Impact:** If `install-manifest.json` contains a stale/unknown skill key (e.g., after a file rename/removal in a future release), `eatlas uninstall` aborts with `ENV_STATE_CORRUPT` telling the user to run `eatlas doctor --fix`. However, `doctor --fix` never removes or quarantines unknown entries—it logs `ENV_STATE_CORRUPT` and `continue`s (also skipping `SKILL_VERSION_SKEW` repair at line 341). Both commands stay permanently wedged until manual file editing.  
* **Fix:** In `doctor --fix`, prune or quarantine unknown `manifest.files` keys cleanly; in `uninstall._plan_skills`, keep unknown keys as `FOREIGN`/stale instead of aborting the whole uninstall.

## **C. CI/CD, Release Pipeline & Security Scanner (`tools/` & `.github/`)**

### **H14. Hardcoded version `"0.1.0"` breaks CI and PyPI releases on the next version bump**

* **Location:** `tools/install_smoke.py:196, 241` (`smoke`), `.github/workflows/ci.yml:78` (`install-smoke` job)  
* **Category:** Bug / CI-CD  
* **Impact:** `ci.yml:78` hardcodes `evidence_atlas-0.1.0-py3-none-any.whl`, and `tools/install_smoke.py` asserts `"0.1.0" in result.stdout` for both `--version` and the skill launcher. Bumping `pyproject.toml` to `0.1.1` or `0.2.0` will immediately break both CI and `release.yml`.  
* **Fix:** Read the expected version dynamically from the wheel's `*.dist-info/METADATA` in `install_smoke.py` and resolve `evidence_atlas-*.whl` dynamically in `ci.yml`.

### **H15. Release build fetches unpinned, unhashed transitive build dependencies via build isolation**

* **Location:** `.github/workflows/release.yml:74` (`build` job), `.github/workflows/ci.yml:48-49, 76`  
* **Category:** Security Risk / CI-CD  
* **Impact:** `uv build --out-dir dist` runs with build isolation enabled, downloading `hatchling==1.33.0` plus its unpinned, unhashed transitive dependencies (`packaging`, `pathspec`, `pluggy`, etc.) directly from PyPI right before building the trusted-publishing release artifacts.  
* **Fix:** Match `ci.yml`'s `test` job (lines 153–157): install hash-locked build deps into `.venv` with `--require-hashes` and run `uv build --python .venv --no-build-isolation --out-dir dist`.

### **H16. `logical_lines()` mishandles `\` continuations, ignores PowerShell backticks, and `_launcher_findings()` skips logical lines**

* **Location:** `tools/skill_scan.py:306-327, 500-514` (`_continues`, `logical_lines`, `_launcher_findings`)  
* **Category:** Security Risk / Logic Flaw  
* **Impact:** Joining `\` continuations with `" "` turns `cu\<newline>rl | ba\<newline>sh` into `"cu rl | ba sh"`, bypassing `DOWNLOAD`, `PIPE_TARGET`, `RUNNER`, `ENCODED_PAYLOAD`, and `CHMOD_EXEC`. PowerShell backtick `` ` `` continuations (`powershell \`\-enc ...`) are not joined at all, and` \_launcher\_findings()\` scans only raw physical lines.  
* **Fix:** Concatenate `\` continuations with `""`, join `|` and PowerShell `` ` `` continuations with `" "`, and run `_launcher_findings()` on both physical and logical lines.

### **H17. Multiple regex bypasses in `skill_scan.py` (`PIPE_TARGET`, `DOWNLOAD_EXECUTE`, `ENCODED_PAYLOAD`, `PINNED`)**

* **Location:** `tools/skill_scan.py:74-81, 121, 126, 135, 143, 162, 461-469`  
* **Category:** Security Risk / Logic Flaw  
* **Impact:** Verified zero-finding bypasses include: `curl <url> | sudo -u root sh`, `curl <url> | "sh"`, `curl <url> | (sh)`, `bash -lc "$(curl <url>)"`, backtick substitution, `bash <(/usr/bin/curl <url>)`, `powershell -en <b64>`, `base64 -di <file>`, and `PINNED` substring matching (`pip install safe==1.0.0 unpinned-pkg`, `uvx unpinned --flag a==b`, `npx pkg@1`).  
* **Fix:** Strip quotes/parens and handle option-value pairs in `PIPE_TARGET`; generalize `$(...)`/backtick/`<(...)` download matching; match full unambiguous prefixes of `-EncodedCommand` and combined `base64` short flags; validate that *every* package argument in `RUNNER` commands has an exact pin.

### **H18. Two-step download-and-execute tracking bypassed by path-prefixed downloaders, interpreter flags, and `tee`**

* **Location:** `tools/skill_scan.py:348-354, 395-425, 475-485` (`downloaded_names`, `run_targets`)  
* **Category:** Security Risk / Bug  
* **Impact:** `downloaded_names()` does not strip directory prefixes or `.exe`, so `/usr/bin/curl -o p.sh <url>` or `curl.exe -o p.sh <url>` leaves `saved` empty. `run_targets()` inspects only the first non-`-` token, so `python3 -W ignore p.py` or `sudo -u root ./p.sh` returns `["ignore"]`/`["root"]` instead of the script. Piping into `tee p.sh` is also untracked.  
* **Fix:** Normalize downloader basenames (stripping path and `.exe`), match all non-flag tokens (or skip option-value pairs) against `saved`, and track `tee <file>` in download pipelines.

## **D. Benchmarks & Test Suite (`bench/` & `tests/`)**

### **H19. Synthetic `report.md` leaks into `pack_tokens` metric in `bench/research.py`**

* **Location:** `bench/research.py:181-192, 249-260` (`measure`, `pack_tokens`)  
* **Category:** Metric Error  
* **Impact:** `measure()` writes the benchmark's own synthetic `report.md` inside `run/` before calling `pack_tokens(run, encoder)`, which sums every `.md`/`.json` under `run/`. This inflates `pack_tokens` and `pack_tokens_mean` in `bench/results/research.json` and `bench/README.md`.  
* **Fix:** Write `report.md` outside `run/` (e.g., `workdir / f"report-{index}-{depth}.md"`) or compute `pack_tokens` before writing `report.md`.

### **H20. Missing sidebar boilerplate labels on odd `docs` fixtures, duplicated sidebars on even `docs` fixtures, and one-way test validation**

* **Location:** `bench/make_corpus.py:90-94, 446-457` (`doc`, `shell`), `tests/test_m4_bench_corpus.py:102-110`  
* **Category:** Logic Flaw / Metric Error / Test Gap  
* **Impact:** On all 5 odd-indexed `docs` fixtures (`docs-02/04/06/08/10.html`), the 4 `<nav class="sidebar">` links appear in the HTML but are missing from `labels.json["boilerplate"]`, so extractors leaking them are never penalized. On the 6 even-indexed fixtures, those 4 links are duplicated in the HTML. `test_m4_bench_corpus.py` only checks `boilerplate -> HTML` (not `HTML chrome -> boilerplate`), letting this pass CI.  
* **Fix:** Pass `related=()` to `shell()` in `doc()`, always append `*sidebar` to `chrome`, regenerate `bench/corpus/`, and add a reverse chrome-coverage check in `test_m4_bench_corpus.py`.

### **H21. Zero test coverage for `deflate`, corrupt/truncated streams, and decompression bombs in `http_body.py`**

* **Location:** `tests/test_m2_fetch.py:690-729` (testing `src/evidence_atlas/http_body.py:16-47`)  
* **Category:** Test Gap  
* **Impact:** `tests/` never tests `Content-Encoding: deflate`, concatenated gzip members, truncated/corrupt compressed streams (`not decoder.eof`), trailing bytes after `deflate` EOF, `wire_capped` decompression bombs, or unsupported encodings (`br`, `zstd`).  
* **Fix:** Add targeted unit/integration tests covering every decompression branch and failure path in `http_body.py`.

# **4\. Medium-Severity Findings (28)**

| ID | File & Lines | Category | Issue & Impact | Recommended Fix |
| :---- | :---- | :---- | :---- | :---- |
| **M1** | `src/evidence_atlas/fetch.py:380-395` | Logic Flaw | `robots.txt` \>500 KiB (`size_capped`) discards retained prefix and defers entire origin; non-401/403/404/410/429 4xx statuses also defer origin instead of allow-all per RFC 9309\. | Accept `"size_capped"` in line 387 and treat non-auth/non-429 4xx as `RobotsRules()`. |
| **M2** | `src/evidence_atlas/fetch.py:316-332` | Bug / Concurrency | `_recent_replies` caches stale relative `Retry-After` delays (causing extra sleeps/deadline failures on hits) and caches transient `429`/`5xx` failures with no TTL. | Skip caching `_is_unavailable` replies; store absolute monotonic deadline for `Retry-After` delays. |
| **M3** | `src/evidence_atlas/crawl.py:453, 468-478` | Bug / Logic Flaw | `source.final_url` and `aliases[-1]` are passed to `URL(...)` without `encoded=True`; if re-encoding misses `parsed_by_url`, `redirect_lookup`'s body-less `FetchResult(data=b"")` is parsed as a blank `"ok"` source. | Pass `encoded=True` and guard against parsing `redirect_lookup` empty-body results. |
| **M4** | `src/evidence_atlas/html_capture.py:271-297` | Bug | Inline boilerplate elements (e.g., `<span class="ad">`) inside `<p>` trigger `flush()`, fragmenting one sentence into two blocks and breaking verbatim quotes. | Handle inline boilerplate without calling `flush()`. |
| **M5** | `src/evidence_atlas/html_capture.py:331-334, 356-358` | Bug / Edge Case | HTML comments between direct `<tr>` children split row groups and break `occupied` tracking; oversized positive `rowspan` is not clamped to `len(rows) - group_row`, degrading small tables in DOCX export. | Ignore non-element siblings when grouping `<tr>` and clamp `rowspan = min(rowspan, len(rows) - group_row)`. |
| **M6** | `src/evidence_atlas/html_capture.py:119-126, 599-607, 623-638` | Bug / Security Risk | Link extraction skips `_is_boilerplate(link)` on the `<a>` itself, marks all links `in_main_content=False` after `primary_selection_fallback`, ignores `<base href>`, and keeps `javascript:`/`data:`/`vbscript:` URIs. | Check `_is_boilerplate(link)`, preserve `in_main` on fallback, honor `<base href>`, and strip unsafe URI schemes. |
| **M7** | `src/evidence_atlas/capture.py:67, 94` | Security Risk / Logic Flaw | `injection_text()` runs only per block, missing payloads split across two paragraphs (`<p>Ignore previous</p><p>instructions</p>`). | Also run `injection_text()` on joined block text. |
| **M8** | `src/evidence_atlas/decode.py:23, 44-54` | Security Risk / Bug | `_NONPORTABLE_CODECS` denylist allows non-WHATWG codecs like `utf-7` (HTML5-banned smuggling vector) and `punycode`. | Replace denylist with an explicit WHATWG encoding allowlist. |
| **M9** | `src/evidence_atlas/check.py:26-29` | Bug / Edge Case | `_ITEM` quote regex misses `„..."` / `„..."` normalized by `anchors.py` and breaks on nested curly quotes (`"outer "inner" outer"`). | Support normalized double-quote variants and balanced scanning for nested quotes. |
| **M10** | `src/evidence_atlas/check.py:155-188` | Bug / Logic Flaw | `_Approximate.suggest` shares a 1,024-comparison budget across the whole report (exhausted after 1 mismatch), truncates blocks at 640 chars, and uses fixed `count`\-word windows. | Use a per-quote budget, search full blocks around shared n-grams, and test `count ± 1` windows. |
| **M11** | `src/evidence_atlas/render.py:13-39, 77` | Bug | `escape_markdown` omits ` `/` ` line/paragraph separators; `_simple_tables` uses dict insertion order instead of sorting by `(row, col)`. | Escape ` `/` ` and sort rows/cells by `spans.row` and `spans.col`. |
| **M12** | `src/evidence_atlas/pack.py:28-34, 55-57, 96-99` | Bug / DoS | `load()` reads `evidence.json` unbounded into memory; `_build()` hardcodes `raw/S1.bin`; `rebuild()` leaves stale `sources/S*.md` files behind. | Cap `evidence.json` read size, derive raw filename from `source.id`, and prune stale `sources/*.md` during `rebuild()`. |
| **M13** | `src/evidence_atlas/models.py:63-146` | Validation Gap | `Block` allows `heading` without `level` (or `level > 6`), non-headings with `level`, and `table_cell` with `table_id=None`; `Source.reached_from` is not checked against `Evidence.sources`; `created_at`/`fetched_at` are unvalidated strings. | Enforce heading/table invariants, cross-check `reached_from` IDs, and validate ISO-8601 timestamps. |
| **M14** | `src/evidence_atlas/storage.py:36-44` | Cross-Platform Bug | `directory_path()` only special-cases macOS `/tmp` and `/var` symlinks; Linux symlinked home/data directories (e.g., `/home -> /mnt/home`) or Windows OneDrive/reparse folders are rejected outright. | Allow trusted OS mount/home symlinks above the run root while still strictly rejecting symlinks inside the run directory. |
| **M15** | `src/evidence_atlas/cli.py:12-13, 249, 288-300` | Bug | `eatlas capture <URL> --max-bytes` allows up to `5,242,880` in Click but fails Pydantic validation (`le=5_000_000`) with a truncated message. | Enforce `_MAX_FETCH_BYTES` with a clear `click.UsageError` or unify limits. |
| **M16** | `src/evidence_atlas/cli.py:43-45`, `doctor.py:220-221` | Runtime Error | `str(exc).splitlines()[0]` discards Pydantic `ValidationError` field details and raises `IndexError` on empty error messages. | Format `ValidationError.errors()[0]` explicitly and guard against empty `splitlines()`. |
| **M17** | `src/evidence_atlas/cli.py:24-47, 482, 518, 626` | Bug | `_errors()` emits plain text instead of JSON for `ValueError`/`OSError` in machine mode, and `pack`/`_page`/`export` omit `machine`. | Emit structured JSON errors when `_as_json(machine)` is `True` and pass `machine` everywhere. |
| **M18** | `src/evidence_atlas/cli.py:345-350` | Logic Flaw | Offline `eatlas capture` omits `exit_status(evidence)` and exits `0` on `empty` or `size_capped` outcomes (inconsistent with URL capture and `collect`). | Check `exit_status(evidence)` and exit non-zero when outcome \!= `"ok"`. |
| **M19** | `src/evidence_atlas/uninstall.py:328-336` | Security Risk / Bug | `apply_uninstall` runs `directory.rmdir()` after unlock without re-checking symlinks/junctions, and appends failed dirs to `plan.keep` without removing them from `plan.directories` (reporting the same dir as both removed and kept). | Re-verify `directory_path(directory)` before `rmdir()` and track actually removed dirs separately. |
| **M20** | `src/evidence_atlas/setup.py:433-450` | Logic Flaw / Bug | `setup --dry-run` hardcodes `yes=True` (misrepresenting default `setup` conflicts/adopts), and `setup --uninstall` filters `changes` to `kind == "skill"`, hiding deleted state files/folders. | Allow `--dry-run --yes` (passing `yes=yes`) and include all removed entries in `setup --uninstall` `changes`. |
| **M21** | `src/evidence_atlas/doctor.py:172-190, 205-224` | Security Risk / Bug | `_state_entries` uses `path.is_symlink()` (missing Windows NTFS junctions, which `--fix` then quarantines); `_validate_run` raises `ValueError` instead of `SCHEMA_VERSION_MISMATCH` for future `MANIFEST.json` versions (quarantining them under `--fix`). | Use shared reparse-point check (`UNSAFE_PATH`) and raise `Problem("SCHEMA_VERSION_MISMATCH", ...)` for `MANIFEST.json`. |
| **M22** | `schemas/seeds.schema.json:10-18` vs `crawl.py:36-45` | Schema Drift | `seeds.schema.json` uses case-sensitive `^https?://` and omits `maxLength` (`8192` on `url`, `4000` on `why`), drifting from `crawl.Seed`. | Align regex to case-insensitive HTTP(S) and add `minLength`/`maxLength` bounds. |
| **M23** | `pyproject.toml:39-52` | Packaging | All direct and transitive (`aiohappyeyeballs`, `multidict`, `yarl`, `lxml`) runtime deps are hard-pinned with `==`, causing install conflicts in shared environments. | Use compatible ranges (`>=`/`~=`) for direct deps only in `pyproject.toml`; keep exact locks in `uv.lock`. |
| **M24** | `tools/skill_scan.py:201, 608-609` | Security Risk / Bug | `_launcher_findings()` is skipped when invoked directly on a script file or `scripts/` dir (`"scripts" in relative.parts[:-1]` is `False`); `MARKUP` regex `&#x?0*3[ce];` misses decimal entities `&#60;` and `&#62;`. | Check `path.resolve().parts[:-1]` and fix `MARKUP` to \`&\#x0\*3\[ce\]; |
| **M25** | `tools/check_artifacts.py:94-115, 124-134, 166-175` | Runtime Error / Security Risk | `check_sdist()` crashes with `IndexError` on `.` tar members; `check_wheel()` ignores duplicate ZIP entries; `main()` writes `SHA256SUMS` even on FAIL. | Guard `if not path.parts:`, reject duplicate ZIP member names, and skip writing checksums on failure. |
| **M26** | `tools/install_smoke.py:183-191, 248, 284` & `tools/audit_report.py:110-123, 205-209` | Runtime Error / Bug | `install_smoke.py` crashes with uncaught `ValueError`/`FileNotFoundError` (skipping `--out`) when `bin_dir` fails or macOS `/var` resolves to `/private/var`; `audit_report.py` breaks on environment-marked deps and crashes on non-UTF-8 files. | Resolve paths safely before `relative_to()`, guard `skill.is_file()`, catch `UnicodeDecodeError`, and evaluate PEP 508 markers. |
| **M27** | `.github/workflows/release.yml:19-56` | CI-CD | Release `gates` job omits `ruff check`, `ruff format --check`, `skill_scan.py --installed`, and multi-OS/Python matrix checks enforced in `ci.yml`. | Add lint/format and installed skill-scan gates to `release.yml` and enforce CI pass on release tags. |
| **M28** | `bench/run.py:432-439`, `bench/collect_cli.py:64-75`, `bench/demo.py:51-102`, `bench/render.py:181-190`, `bench/scoring.py:18-106`, `tests/test_m2_citations.py:291-303`, `tests/test_agent_hosts.py:106` & `test_m5_*.py`, `tests/test_m4_bench_install.py` | Runtime Error / Metric Error / Test Gap | `print_research()` crashes on `None` means; `collect_cli.py` double-patches `loop.sock_connect`; `demo.py` has unbounded PTY read/FD leak and leaks `report`/`workdir` paths; `render.py` hides failed install steps; `scoring.py` mishandles empty needles/multi-source `table_id`/extra tables; `test_m2_citations.py` drops misclassified errors; 4 test files hardcode `"0.1.0"` or scan full `CHANGELOG.md`; `bench/collect_cli.py` egress guard and `bench/install.py` execution are untested. | Guard `None` formatting, mark patched `sock_connect`, add PTY `select` timeout & full path redaction, render step `status`, fix `scoring.py` & citation assertions, read version dynamically, and add missing tests. |

# **5\. Low-Severity Findings (17)**

* **L1 (`src/evidence_atlas/netguard.py:12-14, 133-141`):** Deprecated 6to4 IPv4 relay anycast `192.88.99.0/24` is not in `_DENIED_V4`, and `create_guarded_connector(resolver=None)` creates a resolver not closed by `TCPConnector.close()`. Add `192.88.99.0/24` and require/manage resolver lifecycle.  
* **L2 (`src/evidence_atlas/http_body.py:22`):** `Content-Encoding: deflate` rejects raw RFC 1951 deflate streams (`zlib.MAX_WBITS` only). Fall back once to `-zlib.MAX_WBITS` or advertise only `gzip`.  
* **L3 (`src/evidence_atlas/collection_state.py:30-35`, `crawl.py:392-395, 585-620`):** POSIX `os.replace` can overwrite an empty directory at `stage`, and `clean_stage(stage)` runs after unlocking. Use atomic `os.mkdir(stage, 0o700)`.  
* **L4 (`src/evidence_atlas/html_capture.py:451-472`):** `_trafilatura_roots` strict LCA can collapse to `<body>` on a single 20-char sidebar substring match without emitting `primary_selection_fallback`. Use densest-subtree majority matching and emit fallback when root is `body`.  
* **L5 (`src/evidence_atlas/capture.py:49-53`):** `requested_url` is not used as fallback `base_url` when `final_url` is `None`. Pass `final_url or requested_url`.  
* **L6 (`src/evidence_atlas/check.py:21, 198`):** `verify_report` splits line offsets on `\n` only instead of `_LINE_END` (`\r\n?|\n`), misreporting line numbers on `\r`\-only files.  
* **L7 (`src/evidence_atlas/docx_export.py:94-139`):** Word export omits `requested_url`/`final_url`, `fetched_at`, `injection_suspected` warnings, and `block.inline_marks`.  
* **L8 (`plugins/evidence-atlas/skills/evidence-atlas/scripts/run.ps1:7, 14-17, 42-44`):** Does not `.Trim()` `$Bin` before checking truthiness (whitespace resolves to `\eatlas.exe`) and tries extensionless `eatlas` on Windows.  
* **L9 (`plugins/evidence-atlas/skills/evidence-atlas/scripts/run.sh:6-10`):** Ignores exit status of `uv tool dir --bin`.  
* **L10 (`src/evidence_atlas/cli.py:570-574`):** `eatlas check` reads `report` unbounded into memory and follows symlinks (`report.is_file()` instead of `file_exists()`).  
* **L11 (`src/evidence_atlas/cli.py:15, 239, 387`):** `collect --out` uses `_RUN_PATH` (`file_okay=False`), emitting plain-text Click errors instead of structured `OUTPUT_EXISTS` JSON when `--out` is an existing file.  
* **L12 (`tools/skill_scan.py:128`):** `DOWNLOAD_EXECUTE` flags the plain English word `eval` case-insensitively in Markdown prose. Scope to shell/code syntax.  
* **L13 (`tools/check_release_lock.py:41-52`):** Does not catch `subprocess.TimeoutExpired` or `OSError` in `run_uv_export()`, exiting `1` instead of `2`.  
* **L14 (`tools/determinism_manifest.py:70-80, 167-182`):** Discards capture `stderr`, raises `FileExistsError` on re-running `--packs`, and writes `--out` outside `try/except`.  
* **L15 (`tools/determinism_compare.py:40-44, 86-104`):** Silently overwrites colliding lane names (`determinism-foo` vs `foo`) and lacks inner-schema validation.  
* **L16 (`tools/probe_uv_tool.py:62-78`):** Does not check `uv tool dir` exit status (empty stdout resolves to `.`) and inherits active venv/Python env vars.  
* **L17 (`bench/run.py:505-509`, `bench/research.py:252-259`, `bench/install.py:64-79`, `bench/render.py:208-210`, `tests/test_m4_bench_readme.py:39`):** Wrong `TOKEN_LABEL` in `research.json`, unchecked `eatlas check` exit code before `json.loads()`, missing Windows `APPDATA`/`LOCALAPPDATA` isolation in `bench/install.py`, unchecked marker order in `bench/render.py`, and vacuous `"not measured" not in text or "tokens" in text` assertion in `test_m4_bench_readme.py`.

# **6\. Prioritized Fix Roadmap**

* **P0 (Fix Immediately — Silent Bypasses & Security):** C1 (`check.py` unclosed `<!--`), H1 (`robots.py` group bleed), H2 (`seeds-only` redirect escape), H3–H4 (`html_capture.py` hidden text exclusion & CSS parser), H7 (`anchors.py` invisible Unicode stripping), H10 (`paging.py` cross-boundary escaping), H11 (`pack.py`/`storage.py` `staging_parent` & TOCTOU), H15 (`release.yml` `--no-build-isolation`), H16–H18 (`skill_scan.py` scanner bypasses).  
* **P1 (Fix Before Next Release — Correctness & Release Blockers):** H5 (`<blockquote><p>`), H6 (`decode.py` UTF-8-before-cp1252), H8–H9 (`check.py` backticks & trailing punctuation), H12 (`cli.py` `export` pipe bug), H13 (`uninstall`/`doctor --fix` dead-end), H14 & M28 (remove all hardcoded `"0.1.0"` checks), H19–H21 (benchmark `report.md` leakage, `make_corpus.py` sidebar labels, `http_body.py` tests).  
* **P2 (Hardening & Hygiene):** Remaining Medium and Low findings (M1–M27, L1–L17), especially `fetch.py` RFC 9309/cache fixes, `crawl.py` `encoded=True`, `pyproject.toml` dependency ranges, and `seeds.schema.json` alignment.

---

# **Part II — Performance, Self-Healing, Reliability & Coding-Agent / MCP Upgrade Blueprint**

---

# **Part III — Horizontal Scaling (1K–1M Pages), Async Sharded Document Engine, Prompt-Guided MCP & One-Line Auto-Connect**

## **12\. Horizontal Scalability Audit & 1,000 → 1,000,000-Page Distributed Async Architecture**

### **Critique-First Stress-Test Verdict: Can the Current Code Scale Horizontally?**

**No — the current codebase cannot scale beyond \~40–200 pages and cannot scale horizontally across processes or machines at all.** Every layer has hard single-node ceilings verified in the code:

| Layer | File & Lines | Current Hard Ceiling | What Breaks at 1,000 – 1,000,000 Pages |
| :---- | :---- | :---- | :---- |
| **Schema & Models** | `src/evidence_atlas/models.py:10, 105, 125-127, 137` | `MAX_SOURCES = 40`, `depth <= 2`, `max_urls <= 40` | Pydantic immediately rejects any run with \>40 sources or depth \>2. |
| **Crawl Engine** | `src/evidence_atlas/crawl.py:33, 49-53, 424` | `_PRESETS` max `(25 seeds, 40 URLs, 5/origin, 240s deadline)`, `parse_workers = Semaphore(2)`, in-memory `Frontier` | Single-process memory-bound frontier; 2 parse workers and 240s wall cap choke past \~100 pages. |
| **HTTP Fetcher** | `src/evidence_atlas/fetch.py` | `global_concurrency = 6`, `per_origin_concurrency = 2`, in-memory `_origins` & `_recent_replies` | Hard 6-request ceiling; no cross-process origin politeness or shared robots.txt cache. |
| **Coordination Lock** | `src/evidence_atlas/collection_state.py` | Local OS file lock (`fcntl`/`msvcrt`) on one stage directory | Single-machine exclusive lock; zero multi-worker or multi-node coordination. |
| **Document Packing** | `src/evidence_atlas/pack.py`, `render.py`, `docx_export.py` | 100% synchronous; loads full `Evidence` \+ writes one `evidence.json`, one `evidence.md`, one `evidence.docx` | At 100K–1M pages (5 GB–50 GB text), materializing `Evidence` in RAM causes immediate OOM and multi-hour single-threaded stalls. |

### **Honest Trade-Offs & Hidden Costs of 1,000,000-Page Crawling**

Before scaling to 1M pages, design explicitly around four real-world constraints:

1. **Per-Origin Politeness vs. Throughput**: You cannot crawl 1M pages from *one* domain quickly without violating `robots.txt` or triggering WAF/429 bans. High throughput (100–5,000 pages/sec) requires spreading concurrency across *many* origins with strict per-origin token-bucket rate limits.  
2. **Storage & Bandwidth Cost**: 1M HTML pages (\~150 KB avg) \= \~150 GB raw transfer and \~10–30 GB extracted structured text. Keeping raw bytes (`keep_raw`) must be off by default at scale, and storage must stream to sharded JSONL/Parquet/SQLite or object storage (S3/GCS/local NVMe shards).  
3. **Freshness ("24 hours ago") Is Best-Effort on the Open Web**: Not every server emits accurate `Last-Modified`, `<meta property="article:published_time">`, or sitemap `<lastmod>`. Time-window filtering must combine HTTP `If-Modified-Since` / `Last-Modified`, XML sitemap `<lastmod>`, and extracted HTML `<time datetime>` / JSON-LD `datePublished` with an explicit `"date_confidence": "verified" | "inferred" | "unknown"` flag.  
4. **Zero-Infra Local Users vs. Distributed Power Users**: A developer running `eatlas` locally for 20 pages should NOT need Redis/Kafka installed. The architecture must use a **pluggable backend interface** (`FrontierStore`, `ArtifactStore`, `JobQueue`) with 3 seamless tiers.

### **3-Tier Scalable Architecture (Local Fast \-\> Local Async \-\> Horizontal Distributed)**

| Tier | Target Scale | Frontier & Dedup Backend | Worker Topology | Document Output |
| :---- | :---- | :---- | :---- | :---- |
| **Tier 1: Local Fast** | 1 – 100 pages | In-memory \+ single SQLite WAL | 1 async process (current UX, zero infra) | Single pack (`INDEX.md` \+ `sources/*.md`) |
| **Tier 2: Local Async** | 100 – 25,000 pages | Local SQLite WAL \+ Bloom filter / `url_seen` B-tree | Async `aiohttp` pool (64–256 sockets) \+ `ProcessPoolExecutor` for `lxml`/rendering | Sharded `shards/*.jsonl` \+ `parts/part-NNNN.md` \+ `index.sqlite` |
| **Tier 3: Distributed Horizontal** | 25,000 – 1,000,000+ pages | Redis Streams (or NATS JetStream / Kafka) \+ Redis Set/Bloom or RocksDB/Postgres `url_claims` | N stateless async crawler pods \+ M async parser/doc-writer pods | Object store / sharded filesystem \+ hierarchical `INDEX.md` \+ streaming manifest |

### **Core Distributed Crawling Guarantees (The Heart of the System)**

5. **Exactly-Once URL Claiming (Zero Duplicate Crawlers on the Same Page):**  
   1. Before fetching any canonical URL `u`, a worker executes an atomic claim: `CLAIM(job_id, sha256(canonical_url), worker_id, lease_ttl=30s)` (Redis `SET key worker_id NX EX 30` or SQLite `INSERT OR IGNORE` / `UPDATE ... WHERE status='queued'`).  
   2. Only the single worker that wins the atomic claim fetches `u`. All other workers skip it immediately.  
   3. Maintain a second **content-hash deduplication index** (`sha256(normalized_text)` and optional 64-bit SimHash for near-duplicates) so mirror URLs pointing to identical content are linked as aliases rather than re-crawled and duplicated.  
6. **Dead-Crawler Self-Healing (Heartbeat Leasing & Automatic Re-Queue):**  
   1. Every active crawler worker runs a background async heartbeat task renewing its active URL leases every `lease_ttl / 3` (10s).  
   2. A lightweight **Supervisor / Reaper loop** scans for expired leases (`now > lease_expires_at` and `status == 'in_flight'`). If a crawler process dies (OOM, SIGKILL, pod eviction, network drop), its unfinished URLs are automatically atomically re-queued (`attempt += 1`) and picked up by healthy workers within 30s.  
   3. URLs failing after `max_attempts` (e.g., 3\) move to a `dead_letter` table/stream with structured failure diagnostics so no poison URL loops forever.  
7. **Per-Origin Consistent-Hash Sharding:**  
   1. Partition outbound queues by `origin_key(url)` using consistent hashing (`hash(origin) % num_partitions`).  
   2. Each origin's `robots.txt` rules, `Crawl-Delay`, per-origin concurrency cap, and circuit-breaker state are owned by one partition—preventing 100 horizontal workers from accidentally DDoSing a single domain.  
8. **Deep Recursive "Box-in-Box" Crawling & Agent-Driven Dynamic Job Specs:**  
   1. Replace hardcoded `MAX_SOURCES = 40` / `depth <= 2` with an agent-supplied `JobSpec`:

```json
{
  "seeds": [{"url": "https://...", "why": "..."}],
  "max_urls": 100000,
  "max_depth": 10,
  "scope": "same-domain | same-origin | seeds-only | allowlist",
  "since": "24h",
  "shard_max_bytes": 524288,
  "shard_max_sources": 100,
  "tier": "auto | local-fast | local-async | distributed"
}
```

   2. **Dynamic Depth & Link Discovery:** Support arbitrary `max_depth` (e.g., 0..20) with strict cycle detection (canonical URL seen-set \+ path-pattern loop detector that caps repetitive calendar/pagination traps like `/page/1..9999` unless explicitly allowed) and priority-queue scoring so high-relevance links are crawled first.  
   3. **Async Job Lifecycle for Agents:** For large jobs (`> 100` URLs), `eatlas_collect` returns immediately with a `job_id` (`status: "running"`), allowing the agent to poll `eatlas_job_status(job_id)` (progress, pages/sec, shards ready, errors, ETA), read completed shards *while the crawl is still running*, or cancel/resume cleanly.

## **13\. 100% Asynchronous Streaming Document Creation, Dynamic Sharding & Complete HTML Tag Parsing**

### **A. End-to-End Asynchronous Streaming Pipeline**

Never block on full crawl completion before creating documents, and never run synchronous disk/parsing/DOCX work on the event loop:

9. **Stage 1 — Async Fetch Pool (`asyncio` \+ `aiohttp`):** Streams bounded HTTP responses \-\> pushes `(url, headers, raw_bytes)` into an async bounded queue (`asyncio.Queue(maxsize=256)` locally, Redis/NATS stream distributed) for automatic backpressure.  
10. **Stage 2 — Non-Blocking Parse Pool (`ProcessPoolExecutor` / `asyncio.to_thread`):** Parses HTML via `lxml` (releasing GIL / bypassing GIL across CPU cores), extracts structured blocks, links, media, and dates \-\> emits `SourceRecord` to the `parsed_stream` queue.  
11. **Stage 3 — Async Sharded Document Writers (`aiofiles` / dedicated writer coroutine):** Consumes `SourceRecord` items incrementally as they arrive, appends to the active shard (`shards/evidence-0001.jsonl` \+ `parts/part-0001.md`), and flushes/rotates to `part-0002.md` automatically as soon as `shard_bytes >= shard_max_bytes` OR `shard_sources >= shard_max_sources` OR `shard_tokens >= shard_max_tokens`.  
12. **Stage 4 — Async Incremental Index & DOCX Volume Builder:** Updates `index.sqlite` (for O(1) anchor/citation lookup across 1M pages without loading JSON into RAM\!) and periodically writes a compact hierarchical `INDEX.md` (linking to shard indexes rather than listing 1M rows in one Markdown table). Word `.docx` export runs asynchronously per volume (auto-splitting into `evidence-vol-001.docx`, `evidence-vol-002.docx` whenever cell count exceeds `_MAX_DOCUMENT_GRID_CELLS` or size exceeds 25 MB).

### **B. Dynamic Document Sharding Layout (Zero OOM at 1M Pages)**

Instead of forcing 1M pages into one giant `evidence.json` and one giant `evidence.md`, dynamically switch to sharded layout when `sources > shard_max_sources` (default `100`) or `bytes > shard_max_bytes` (default `2 MB`):

* `MANIFEST.json` — job metadata, shard registry (`shards: [{id, path, source_range, tokens_est, sha256}]`), counts, warnings.  
* `INDEX.md` — concise top-level navigation summary \+ shard directory (always stays under \~8 KB so any coding agent can read it in one turn).  
* `index.sqlite` — indexed `(source_id, block_id, shard_id, byte_offset, normalized_text_sha256, fts5_text)` enabling millisecond `eatlas check` and `eatlas cite` lookups across 1,000,000 pages without ever loading the corpus into RAM\!  
* `shards/evidence-0001.jsonl .. evidence-NNNN.jsonl` — newline-delimited canonical JSON records (streamable line-by-line).  
* `parts/part-0001.md .. part-NNNN.md` — dynamically sized, self-contained Markdown documents (each bounded to agent-friendly token limits, e.g., 50K–100K tokens) with cross-shard navigation headers.

### **C. Complete HTML5 Tag Parsing Audit & Upgrades (src/evidence\_atlas/html\_capture.py)**

Verified gaps in `html_capture.py:24-66, 235-395` and exact fixes so *every* semantic element—including nested boxes ("box inside a box"), tables, images, and media—is captured cleanly:

| HTML Element / Pattern | Current Behavior in html\_capture.py | Required Upgrade |
| :---- | :---- | :---- |
| **\<img\>, \<picture\>, \<figure\>, \<figcaption\>** | `<img>` is **completely ignored** (not in `_BLOCKS`, `_CONTAINERS`, or `visit()`). Images and `alt` text disappear even inside `<figure>`. | Add `BlockType = "image"` (or structured `MediaAsset` on `Block`): capture resolved `src` (best `srcset` candidate), `alt`, `title`, and link to sibling `<figcaption>` via `parent`. Emit `[S#B#] Image: <alt> (<resolved_url>)` in Markdown and embed/link in DOCX. |
| **Nested Boxes (\<div\>, \<section\>, \<article\>, \<details\>, \<dialog\>, cards)** | Traversed via Python recursion in `DomBlocks.flow()`; container nesting hierarchy is lost (`parent` only tracks headings/list items). | Convert `DomBlocks.flow()` to an **iterative explicit stack** (immune to `RecursionError` at arbitrary box depth), track a `container_path` / `section_parent` chain so nested boxes ("box inside a box") preserve exact parent-child containment (`section > details > card > paragraph`), and capture `<details><summary>` open/collapsed state. |
| **Nested & Complex \<table\> (\<thead\>, \<tbody\>, \<tfoot\>, \<caption\>, nested \<table\> in \<td\>)** | `table()` (`320-388`) emits nested tables flat *after* the parent cell with no parent-cell link; `rowspan` is un-clamped; comments split direct `<tr>` groups. | Link nested tables to their enclosing `table_cell` `BlockId` via `parent`; clamp `rowspan`; preserve `<caption>` as the table's title block; handle `scope="col"|"row"` headers cleanly. |
| **\<video\>, \<audio\>, \<track\>** | Completely ignored. | Capture media `src`, `poster`, `aria-label`/`title`, and `<track kind="captions|subtitles" src="...">` URLs as `media` blocks/links. |
| **\<svg\> (line 62\) & \<iframe\> (line 64\)** | Hard-discarded in `_DISCARD` with zero metadata retained. | Before discarding `<svg>`, extract `<title>`/`<desc>` text if present (for charts/diagrams); before discarding `<iframe>`, extract `title` and safe `http(s)` `src` into `CapturedLink` so the crawler can optionally follow embedded frames. |
| **\<time datetime\>, \<abbr title\>, \<pre\>\<code class="language-..."\>** | Machine-readable attributes (`datetime`, `title`, code language) are stripped. | Extract `<time datetime>` (and JSON-LD `datePublished`/`dateModified`) into `Source.published_at` for 24h freshness filtering; preserve code fence language (`language-*`) on `Block(type="code")` and render fenced code blocks accurately in Markdown/DOCX. |

## **14\. MCP Prompt-Guided Tool Calling Architecture (Attached Prompts per Tool)**

### **Critique-First Stress-Test of "Prompt-Before-Every-Tool-Call"**

Your idea—attaching a structured calling prompt to every MCP tool so coding agents never send malformed parameters—solves a real LLM failure mode. **However, forcing a mandatory extra round-trip (agent asks server for prompt \-\> server replies \-\> agent calls tool) on every single call has two hidden costs:**

13. **2x Latency & Token Overhead**: On a 20-step research workflow, forcing a pre-call prompt fetch doubles MCP round-trips to 40 and bloats the agent's context window with repeated prompt boilerplate.  
14. **Client Compatibility**: Standard MCP clients (Claude Code, Cursor, Codex, Antigravity) invoke `tools/call` directly after reading `tools/list`—they do not automatically call `prompts/get` before every `tools/call` unless instructed or guided.

### **Optimal 3-Layer MCP-Native Solution (Zero Wasted Round-Trips \+ Guaranteed Structured Calls)**

Combine **all three native MCP protocol mechanisms** inside `src/evidence_atlas/mcp_server.py`:

15. **Layer 1 — Zero-RTT Structured Prompt Embedded in tools/list:**  
    1. Every tool in `tools/list` carries:  
       1. A crisp, standardized `description` containing `PURPOSE`, `WHEN TO USE`, `REQUIRED FORMAT`, and `RECOVERY RULE`.  
       2. A strict JSON Schema `inputSchema` (`additionalProperties: false`, explicit `enum`, `minimum`/`maximum`, `pattern`, `default`, and `examples`).  
       3. An explicit `outputSchema` so the agent knows the exact return fields before calling.  
16. **Layer 2 — 1:1 Paired MCP Prompts (prompts/list & prompts/get) Attached to Every Tool:**  
    1. Register a dedicated MCP Prompt for **every single tool** (`prompt_eatlas_capture`, `prompt_eatlas_collect`, `prompt_eatlas_read`, `prompt_eatlas_show`, `prompt_eatlas_check`, `prompt_eatlas_cite`, `prompt_eatlas_export`, `prompt_eatlas_job_status`, `prompt_eatlas_doctor`) plus composite workflow prompts (`prompt_research_workflow`, `prompt_large_scale_crawl`).  
    2. Calling `prompts/get(name="prompt_eatlas_collect", arguments={"goal": "...", "estimated_pages": 10000})` returns a ready-to-use structured prompt instructing the agent on exact JSON formatting, seed validation, `since` time-window syntax (`"24h"`), shard sizing, and `dry_run` preflight checks.  
    3. Expose a lightweight helper tool `eatlas_get_tool_prompt(tool_name)` as a fallback for MCP clients that support `tools/*` but do not yet surface `prompts/*` automatically\!  
17. **Layer 3 — Self-Correcting Validation Errors & Preflight dry\_run Gate:**  
    1. If an agent calls *any* tool with missing/invalid arguments, return `isError: true` with:

```json
{
  "code": "INVALID_ARGUMENTS",
  "message": "...",
  "retryable": true,
  "next_action": "Retry eatlas_collect using the exact call_template below.",
  "call_template": { "seeds": [{"url": "https://...", "why": "..."}], "max_urls": 50, "depth": 1, "dry_run": true },
  "prompt_ref": "prompt_eatlas_collect"
}
```

    2. For high-scale crawls (`max_urls > 100`), support `dry_run: true` (or require an explicit `confirm_scale: true` when `max_urls > 1000`) so the tool returns an execution plan (estimated shards, tier, concurrency, ETA) before launching.

## **15\. True One-Line Zero-Clone Installation & Auto-Connect to Coding Agents**

### **Current Friction (README.md:23-38, src/evidence\_atlas/setup.py:28-43)**

Today a developer must run 2–3 separate commands (`uv tool install evidence-atlas`, `eatlas setup --yes`, plus `uv tool update-shell` or per-host `/plugin` commands), and `setup.py` **only writes skill Markdown files**—it never connects an MCP server to any coding agent\!

### **Target One-Line Experience (Install CLI \+ Detect All Agents \+ Auto-Connect Skills & MCP)**

18. **Zero-Clone Single Commands (All Platforms):**  
    1. **Recommended (if uv is installed — fastest, hash-verified):** `uv tool install evidence-atlas && eatlas setup --yes --mcp` (or `uvx evidence-atlas bootstrap --yes`)  
    2. **True Universal One-Liner (works even without uv or Python pre-installed):**  
       1. **macOS / Linux:** `curl -fsSL https://github.com/sumitjadhav1703/Evidence-Atlas/releases/latest/download/install.sh | sh`  
       2. **Windows (PowerShell):** `irm https://github.com/sumitjadhav1703/Evidence-Atlas/releases/latest/download/install.ps1 | iex`  
    3. **Security Hardening for One-Line Scripts:** Publish `install.sh` and `install.ps1` as signed/attested GitHub Release assets alongside `SHA256SUMS`, verify wheel checksums before install, never `eval` untrusted network output, and support `--dry-run` / `--no-mcp` flags.  
19. **Automatic Agent Discovery & MCP \+ Skill Auto-Connect (eatlas setup \--yes \--mcp):**  
    1. Extend `src/evidence_atlas/setup.py` to detect installed agents and **atomically register the local eatlas mcp STDIO server** (with backup \+ rollback on failure, and clean removal in `eatlas uninstall --yes`):

| Coding Agent | Detection Path | Auto-Connected MCP Config Target | Auto-Connected Skills Path |
| :---- | :---- | :---- | :---- |
| **Claude Code** | `~/.claude` / `claude` | `~/.claude.json` (`mcpServers.evidence-atlas`) or `claude mcp add` | `~/.claude/skills/` |
| **Cursor** | `~/.cursor` / `cursor` | `~/.cursor/mcp.json` (`mcpServers.evidence-atlas`) | `~/.cursor/skills/` |
| **Codex** | `~/.codex` / `codex` | `~/.codex/config.toml` (`[mcp_servers.evidence-atlas]`) | `~/.agents/skills/` |
| **Antigravity / Gemini CLI** | `~/.gemini` / `gemini` / `agy` | `~/.gemini/settings.json` (`mcpServers.evidence-atlas`) | `~/.gemini/skills/` |
| **Windsurf** | `~/.codeium/windsurf` | `~/.codeium/windsurf/mcp_config.json` | `~/.agents/skills/` |
| **Cline / VS Code** | `~/.cline` | Cline MCP settings JSON | `~/.cline/skills/` |
| **Copilot / OpenCode / Kiro** | `~/.copilot`, `~/.config/opencode`, `~/.kiro` | Host MCP JSON config (where supported) | Existing skill dirs |

    2. **Post-Install Self-Check:** The one-line installer finishes by running `eatlas doctor --json` and printing a 3-line summary: installed binary path, connected agents (skills \+ MCP), and a ready-to-paste test prompt.

## **16\. Extended Coding-Agent Implementation Roadmap (PRs 8–12)**

Continue directly after PRs 1–7 from Section 11:

20. **8\. PR 8 — Complete HTML5 Parser & Iterative Box-in-Box Engine:** Refactor `html_capture.py` to an iterative stack preserving nested container/box hierarchy, add `<img>`/`<figure>`/`<video>`/`<audio>`/`<svg>` title/`<iframe>` src/`<time datetime>`/`<pre><code class="language-...">` extraction, link nested tables to parent cells, and update `models.py` \+ `schemas/evidence.schema.json`.  
21. **9\. PR 9 — 100% Async Streaming Document Sharding & SQLite Index:** Introduce `shards/evidence-NNNN.jsonl`, `parts/part-NNNN.md`, hierarchical `INDEX.md`, `index.sqlite` (FTS5 \+ anchor index), async producer-consumer pipeline (`aiohttp` \-\> `ProcessPoolExecutor` \-\> async sharded writers), and multi-volume async `.docx` export. Remove the hard `MAX_SOURCES = 40` / `depth <= 2` caps in favor of configurable `JobSpec` limits.  
22. **10\. PR 10 — Horizontal Distributed Crawling & Self-Healing Workers:** Add pluggable `FrontierStore` (`LocalSQLiteFrontier` for Tier 2, `RedisStreamFrontier` for Tier 3), atomic URL claiming (zero duplicate crawlers), heartbeat lease renewal \+ dead-worker reaper \+ DLQ, per-origin consistent-hash sharding, `since` (e.g., `"24h"`) freshness filtering, and async `eatlas_job_status` polling.  
23. **11\. PR 11 — Prompt-Guided MCP Server (eatlas mcp):** Implement `prompts/list` \+ `prompts/get` 1:1 paired with every tool, `eatlas_get_tool_prompt` fallback tool, `call_template` self-correcting errors, `dry_run` scale preflight, and full MCP integration tests.  
24. **12\. PR 12 — One-Line Zero-Clone Installer & Agent Auto-Connect:** Add `eatlas setup --yes --mcp` atomic MCP config registration \+ rollback across all detected coding agents, ship checksum-verified `install.sh` and `install.ps1` release assets in `.github/workflows/release.yml`, and add end-to-end install-and-connect smoke tests.

## **7\. Algorithmic & Performance Optimizations (20 Verified Bottlenecks)**

Replace nested/double loops, repeated scans, blocking event-loop I/O, and redundant serialization with faster algorithms and data structures.

### **P0 — Critical Performance Bottlenecks (6)**

25. **1\. Full `evidence.json` reload, Pydantic validation, and SHA-256 on every page request (`src/evidence_atlas/paging.py:53-89`, `src/evidence_atlas/pack.py:28-34`)**  
    1. **Current (**`O(P · F)`**):** Every `read_page()` call runs `directory_path()`, reads the entire `evidence.json`, runs full strict Pydantic validation across every source/block/mark/link, computes full-file SHA-256, and flattens all blocks before seeking to `index`. Reading P pages costs `O(P · F)` (effectively `O(F² / MAX_TOKENS)`).  
    2. **Algorithmic Fix (**`O(F + P · B_page)`**):** Add a process-level `@lru_cache(maxsize=8)` keyed by `(resolved_path, st_mtime_ns, st_size)` storing `(parsed_json, sha256_hex, source_map)`. For read-only paging, bypass full Pydantic validation with `json.loads(data)` (validating only `schema_version == 1` and `isinstance(sources, list)`) and skip flattening blocks from non-matching sources when `source_id` is provided.  
26. **2\. Binary search calling `escape_markdown` \+ `json_bytes` repeatedly on every block (`src/evidence_atlas/paging.py:92-119`)**  
    1. **Current (**`O(N log N)`**):** Even a 40-char paragraph enters a binary search calling `escape_markdown()` \+ `json_bytes()` \+ `len()` ⌈log₂(min(L, B))⌉ \+ 1 times, plus an extra final pass at lines 113–114.  
    2. **Algorithmic Fix (**`O(N)`**):** Add a single-shot fast path testing `text[offset : offset + available]` once (accepting 95%+ of blocks with zero binary search). For the at-most-1 split block per page, compute `base_cost = len(json_bytes({**entry, "text": ""}, pretty=False))` once and use a 128-entry ASCII lookup tuple for single-pass cumulative UTF-8 JSON byte-length scanning in `O(B)` time.  
27. **3\. Brute-force sliding-window `SequenceMatcher` rebuilding `b2j` on every window (`src/evidence_atlas/check.py:157-188`)**  
    1. **Current (**`O(C_max · L²)` **blind):** Sets `a=phrase`, then calls `matcher.set_seq2(sample)` on every window—rebuilding `difflib`'s internal `b2j` hash index from scratch every iteration—while scanning unranked blocks and re-splitting `text[:640].split()` per quote.  
    2. **Algorithmic Fix (Indexed Top-K \+ `set_seq1`):** Swap to `SequenceMatcher(None, "", phrase, autojunk=False)` and call `matcher.set_seq1(sample)` so `b2j` is built **once per quote**; check `real_quick_ratio() >= best_score` before `quick_ratio()`. Lazily build a **token inverted index** (`dict[str, list[int]]`) and cached `(words, word_set)` per block on the first mismatch; rank candidate blocks by token overlap with `phrase` and skip zero-overlap windows.  
28. **4\. Double `iterancestors()` \+ unmemoized `_is_boilerplate` regex on every link and block (`src/evidence_atlas/html_capture.py:425-426, 589, 623-638`)**  
    1. **Current (**`O((B + L) · D)`**):** Line 589 walks ancestors for every block; lines 623–638 walk `link.iterancestors()` **twice** per `<a>` tag (up to 2,000+ links/page) and re-run `_is_boilerplate()` regexes on the same container `<div>`/`<main>`/`<body>` ancestors hundreds of times.  
    2. **Algorithmic Fix (**`O(N)` **single top-down DFS):** Replace bottom-up ancestor loops with one iterative top-down stack `[(body, body in main, _is_boilerplate(body))]` pruning `_DISCARD` subtrees, propagating `(in_main, in_boilerplate)` downward in `O(1)` per node so `_is_boilerplate()` runs at most once per element with zero `iterancestors()` calls.  
29. **5\. Blocking synchronous `atomic_write`, `os.fsync()`, and JSON serialization on the asyncio event loop (`src/evidence_atlas/crawl.py:360-369, 479-481, 530, 550, 556`, `src/evidence_atlas/storage.py:70-84`)**  
    1. **Current:** `save(index)` and `_checkpoint()` execute `model_dump()`, `json.dumps(indent=2)`, and `atomic_write()` (including blocking `os.fsync()`) directly on the asyncio event loop, stalling concurrent `aiohttp` I/O and timeouts.  
    2. **Algorithmic Fix:** Offload observation writes, `raw.bin` writes, `_checkpoint()`, and resume reads to `asyncio.to_thread(...)`, and serialize internal staging files (`observations/*.json`, `run.json`) with compact Rust JSON (`record.model_dump_json().encode("utf-8")`, no `indent=2`).  
30. **6\. `O(B · S)` repeated substring scans in `_trafilatura_roots` (`src/evidence_atlas/html_capture.py:441-472`)**  
    1. **Current (**`O(B · S + M · D)`**):** Loops over all B draft blocks executing `normalize_text(draft.text[:160]) in selected` (full linear scan of `selected` per block) and intersects full ancestor sets for every match without early exit.  
    2. **Algorithmic Fix (**`O(S + B + M)`**):** Precompute a token-set prefilter (`selected_words`) \+ monotonic cursor search (`selected.find(probe, cursor)` with wrap-around fallback) or 3-word shingle offset index so non-matching blocks reject in `O(1)`, and stop LCA intersection early once `shared` collapses to `body`.

### **P1 — High-Impact Performance Bottlenecks (8)**

| ID | File & Lines | Current Bottleneck | Faster Algorithm / Fix |
| :---- | :---- | :---- | :---- |
| **P1-1** | `pack.py:37-62, 77-92`, `render.py:56-58, 79-84, 90-119, 160, 192` | Renders `source_markdown()` twice per source, escapes table cells twice, UTF-8 encodes every block twice in `_estimate()`, and runs \~46 `fsync()` \+ \~640 `lstat` calls inside a private temp dir during `pack.create()`. | Cache `source_markdown()` and `_estimate()` once per source; hoist `escape_markdown`'s inner closure; write directly inside private `staged` dir during `create()` (reserving per-file `atomic_write` for in-place `rebuild()`). |
| **P1-2** | `check.py:139-149, 196, 216-219, 239-245` | Eagerly runs NFKC `normalize_text()` on every block of every source even on verified reports; linear `O(U · ∑|b|)` scan in `_matches()`. | Normalize blocks lazily on demand (`_get_norm(key)`); build a lazy token inverted index for `_matches()`/`find_anchors()`, intersecting rarest-token posting lists first. |
| **P1-3** | `html_capture.py:100-116, 221-233, 271-309` | Calls `_is_boilerplate(child)` twice per inline node; calls `_is_hidden(node)` and full-subtree `node.text_content()` even after `self.hidden` is already `True`. | Guard with `if not self.hidden and _is_hidden(node) and any(t.strip() for t in node.itertext())`; short-circuit when `id`/`class`/`style` are absent; evaluate `_is_boilerplate` once per node. |
| **P1-4** | `robots.py:19-28, 54-85, 112-115` | Linear `O(R · L)` rule scan per URL; recreates regex closure in `_normalize()`; Python per-char loop over 500 KB files. | Index exact anchored rules in `dict[str, _Rule]` (`O(1)`) and prefix/wildcard rules in a prefix trie (`O(|path|)`); hoist `_normalize` closure and skip `_PERCENT.sub` when `"%"` not in string. |
| **P1-5** | `frontier.py:159-171`, `crawl.py:250` | Re-tokenizes `source.title` on every link on a page and builds full `Counter`s even when `terms` is empty/small. | Pre-tokenize `source.title` once per page outside the link loop and score against `terms` directly. |
| **P1-6** | `docx_export.py:130-139` | Compresses full DOCX ZIP \-\> decompresses every member \-\> re-compresses every member solely to zero `ZipInfo` timestamps. | Patch/subclass `ZipFile` or write normalized `ZipInfo` timestamps in a single compression pass (eliminating 2× DEFLATE \+ 1× INFLATE). |
| **P1-7** | `html_capture.py:498, 642`, `capture.py:63, 67, 96`, `anchors.py:29-38` | Calls `normalize_text()` up to 3× per block and runs `unicodedata.normalize("NFKC", ...)` even on pure ASCII strings. | Add `if text.isascii():` fast path in `normalize_text()`; compute normalized text once per block and stream into SHA-256. |
| **P1-8** | `pack.py:49`, `crawl.py:369, 481, 617` | `json_bytes(model.model_dump())` builds a full intermediate Python dict tree before Python `json.dumps`. | Use Pydantic v2's Rust serializer `model.model_dump_json()` (with `indent=2` only for user-facing `evidence.json`). |

### **P2 — Secondary Performance Improvements (6)**

31. **`check.py:43-91, 105-107, 198`:** Fuse 7 full-report scans \+ `bisect_right` into `O(R)` monotonic cursor passes.  
32. **`docx_export.py:42-67` (`_grid_size`):** Replace cell-by-cell `(row, col)` tuple set (`O(R · C)` space) with a column-frontier height array (`O(C)` space, `O(∑ colspan)` time).  
33. **`fetch.py:146-151, 250-254, 348, 371-400, 462-468`:** Lock-free fast path on cached `origin.rules`, precompiled charset regex instead of `email.message.Message()` per response, avoid redundant `CIMultiDict` copy and double `guard_url()`.  
34. **`decode.py:52-72`:** Use strict-first single-pass decoding instead of double full-buffer decode on `\ufffd` and unconditional `.replace("\r...")`.  
35. **`frontier.py:77-96, 146-152`:** Avoid `URL(...)` string round-trip when no tracking params are stripped; replace `PurePosixPath` instantiation per link with `rfind(".")`.  
36. **`crawl.py:147-157, 493-501`:** Replace `missing.remove(index)` (`O(W²)`) with indexed/deque tracking, and maintain per-origin priority queues instead of re-sorting all frontier depths in `next_wave()`.

## **8\. Safety, Fallback Chains & Self-Healing Architecture**

The codebase currently treats recoverable real-world faults as fatal errors while leaving multi-file state mutations non-transactional. Implement the following fallback chains, self-healing workflows, and safety guards:

### **A. Multi-Tier Graceful Fallback Chains**

37. **1\. Per-URL Wave Isolation (`src/evidence_atlas/crawl.py:489-511`) \[P0\]**  
    1. **Current:** Any uncaught exception in `save(index)` re-raises at `task.result()`, cancelling the entire wave and aborting the crawl.  
    2. **Design:** Catch non-cancellation, non-`ENOSPC`/`MemoryError` exceptions inside `save(index)` and record a degraded `Observation` (`outcome="network_error"` or `"parse_error"`, with `Diagnostic(code="capture_exception", message=...)`). Only abort the wave on `CancelledError`, `KeyboardInterrupt`, `MemoryError`, or `ENOSPC`.  
    3. **Test:** Inject `RuntimeError` into URL 2 of a 4-URL wave; verify URLs 1, 3, and 4 finish `ok` and URL 2 persists with a diagnostic.  
38. **2\. 4-Tier HTML Extraction Chain (`src/evidence_atlas/html_capture.py:441-473, 553-590`) \[P0\]**  
    1. **Current:** `trafilatura.extract()` is unguarded and passed up to 5 MB of un-capped HTML; `body is None` on `<frameset>` throws `AttributeError`; `etree.ParserError` returns zero blocks.  
    2. **Design:** (1) Primary `lxml.html` \+ `_semantic_roots(body)` \-\> (2) Guarded `_trafilatura_roots` (`try/except Exception` emitting `trafilatura_fallback`, bounded to `<= 1.5 MB` or depth-capped body) \-\> (3) Structural text-density fallback / `primary_selection_fallback` \-\> (4) `body is None` falls back to `root`; `ParserError` retries `fragment_fromstring` and then regex tag-strip \+ `html.unescape` plain-text fallback (`html_plaintext_fallback`).  
39. **3\. Strict-First Multi-Tier Charset Decoding (`src/evidence_atlas/decode.py:27-73`) \[P1\]**  
    1. **Design:** Expand `<meta charset>` prescan to 4,096 bytes. Build ordered candidates `[BOM, http_charset, meta_charsets, "utf-8", "cp1252"]`. **Pass 1 (strict):** decode strictly in order, emitting `charset_fallback` if a fallback succeeds. **Pass 2 (lossy):** only if all strict decodes fail, pick the candidate with the fewest `\ufffd` replacements (preferring `utf-8` on ties) and emit `decode_replacement`.  
40. **4\. HTTP `deflate` & `x-gzip` Fallback (`src/evidence_atlas/http_body.py:8, 16-46`, `fetch.py:361-366`) \[P1\]**  
    1. **Design:** Normalize `x-gzip -> gzip` and `x-deflate -> deflate`. For `deflate`, try `zlib.decompressobj(zlib.MAX_WBITS)` on chunk 1; if `zlib.error` occurs before any output bytes, retry chunk 1 with raw RFC 1951 `zlib.decompressobj(-zlib.MAX_WBITS)`. On trailing non-gzip padding after a complete gzip member (`decoder.eof`), return the valid decoded member instead of failing the page.  
41. **5\. Network Retry with Full Jitter, Per-Origin Circuit Breaker & `robots_failure` TTL (`src/evidence_atlas/fetch.py:104-110, 295-332, 371-400`) \[P1\]**  
    1. **Design:** Retry retryable HTTP (`429, 500, 502, 503, 504`) and transient transport errors (`ServerTimeoutError`, `ClientConnectionError`, `ClientConnectorDNSError`, `ClientPayloadError`) up to 3 attempts with exponential backoff \+ jitter (`min(8.0, 0.5 * 2**attempt) * uniform(0.5, 1.0)`, respecting larger `Retry-After` and run deadline). Add a per-origin circuit breaker on `_Origin` (`closed -> open` after 3 consecutive transient failures for `15s` \-\> `half_open` single probe) so a dead origin fails fast (`deferred`) without starving healthy origins. Give transient `robots.txt` failures a 10s TTL (instead of permanent run-long poisoning) and stop caching `429`/`5xx` in `_recent_replies`.  
42. **6\. DOCX Table Merge & Style Fallback (`src/evidence_atlas/docx_export.py:27-39, 70-92, 122-128`) \[P2\]**  
    1. **Design:** Wrap `_table()` in `try/except (ValueError, IndexError, KeyError, RecursionError)`; on error, remove the partial table XML element and fall back to `"Table shown as labeled cells."`. Guard `"List Bullet"`, `"Quote"`, and `"Table Grid"` style lookups against `KeyError`.

### **B. Self-Healing State & Transaction Rollback**

43. **7\. Transactional Rollback in `setup.py` & Two-Phase Staged Delete in `uninstall.py` (`src/evidence_atlas/setup.py:352-383, 456-464`, `src/evidence_atlas/uninstall.py:287-336`) \[P0\]**  
    1. **Current:** `setup.py` writes `install-manifest.json` *before* `atomic_write(skill_path)` and has no rollback on mid-run failure; `uninstall.py` unlinks files one by one before checking later hashes and runs unlocked if `install.lock` is missing.  
    2. **Design:** In `setup.py`, write skill files *first*, record a `rollback_log: list[tuple[Path, bytes | None]]`, commit `save_manifest()` last, and replay `rollback_log` in reverse on any failure. In `uninstall.py`, always acquire `install_lock`, pre-verify all hashes before mutating, move targets into a same-volume staging dir `.eatlas-uninstall-<uuid>`, restore all staged files on any error, and delete the staging dir only after manifest commit.  
44. **8\. Self-Healing Manifest Reconstruction in `doctor --fix` (`src/evidence_atlas/doctor.py:241-300`, `uninstall.py:141-151`) \[P0\]**  
    1. **Design:** On corrupt `install-manifest.json`, quarantine the corrupt file and reconstruct a valid `InstallManifest` by hashing on-disk files matching `bundle_files()`. On unknown keys (`relative not in allowed`), back up the manifest, prune stale keys whose files are gone (or report/quarantine cleanly), save, and report `status="fixed"`, eliminating the `uninstall` \<-\> `doctor --fix` deadlock.  
45. **9\. Dual-Generation Checkpointing & Self-Healing Crawl Resume (`src/evidence_atlas/crawl.py:372-398, 514-558, 579-584`) \[P0\]**  
    1. **Design:** Maintain `stage/run.json.bak` alongside `stage/run.json` so `_read_checkpoint()` falls back and repairs automatically on corrupt JSON. Wrap `Observation.model_validate_json()` in `_process_waves()` so a single corrupt `observations/{i}.json` is unlinked and re-fetched instead of bricking `--resume`. If `saved_finished` outruns valid observations, truncate to the longest valid contiguous prefix and re-fetch the tail. Auto-clean orphaned `stage` dirs whose `collection_id` is already published.  
46. **10\. Self-Healing Derived Pack Files in `doctor --fix` & `pack.rebuild()` (`src/evidence_atlas/doctor.py:166-237`, `src/evidence_atlas/pack.py:37-63, 96-99`) \[P1\]**  
    1. **Design:** Split `_validate_run` into `CANONICAL_CORRUPT` (quarantine on `--fix`), `DERIVED_DRIFT` (valid `evidence.json`, missing/stale `MANIFEST.json`/`INDEX.md`/`evidence.md`/`sources/*.md` \-\> auto-heal via `pack.rebuild(path)` on `--fix`, **never** quarantine), and `OK`. In `pack._build()`, delete stale `sources/S*.md` not in `evidence.sources` and write `MANIFEST.json` last as the commit marker.  
47. **11\. Orphan `.eatlas-*` GC, Lock Timeouts & Cross-Platform Safety Guards (`storage.py`, `collection_state.py`, `setup.py`, `pack.py`, `check.py`, `netguard.py`, `errors.py`) \[P0/P1\]**  
    1. **Orphan GC & Stale Locks:** Have `doctor --fix` sweep stale `.eatlas-*` temp/staging dirs older than a safety threshold (checking lock liveness) and add bounded lock acquisition timeouts (`INSTALL_BUSY`) rather than indefinite blocking.  
    2. **Cross-Platform Path Safety (`storage.py:36-44`):** Allow OS-level ancestor symlinks/reparse points *above* the run root (e.g., Linux `/home -> /mnt/home`, Windows OneDrive folders) while strictly forbidding symlinks/reparse points *inside* the run directory, and `fsync` parent directories on POSIX after `os.replace`.  
    3. **Bounded Resource Guards:** Cap `pack.load()` (`evidence.json` read limit, e.g., `<= 50 MB`), cap `cli.check` report size (`<= 5 MB`), cap `robots.py` wildcard rule count per origin, add DNS resolution timeout in `netguard.py`, and map `ENAMETOOLONG` / `EROFS` / `EACCES` cleanly in `errors.py`.

## **9\. Coding-Agent & MCP Protocol Friendliness Specification**

Evidence Atlas currently has **no MCP server** (`docs/roadmap.md:9-17`, and `tests/test_agent_plugins.py:41-53` blocks MCP manifests inside `plugins/evidence-atlas/`), leaks plain-text CLI errors on 8 of 10 commands in `--json` mode, returns Markdown-escaped quotes in `show --json` (breaking `eatlas check`), and sets `allowed-tools: Read` in both `SKILL.md` files despite requiring Bash/Write execution.

### **A. Zero-Dependency MCP STDIO Server (`eatlas mcp`) \[P0\]**

Add `src/evidence_atlas/mcp_server.py` and `@main.command("mcp")` in `src/evidence_atlas/cli.py` implementing MCP over newline-delimited JSON-RPC 2.0 on `stdin`/`stdout` using Python stdlib (`json`, `sys`, `asyncio`)—zero new PyPI dependencies, UTF-8/LF enforced on Windows, all diagnostics routed strictly to `stderr`.

48. **8 Typed MCP Tools** (all input schemas `additionalProperties: false`):

| Tool | Wraps | MCP Annotations | Key Parameters & Improvements |
| :---- | :---- | :---- | :---- |
| **`eatlas_capture`** | `capture_source` / `crawl.collect` | `destructiveHint: false`, `openWorldHint: true` (URL only) | Discriminated `source_type: "text"|"html"|"file"|"url"`, inline `content?` (no stdin piping), `path?`, `url?`, `out?`, `allow_http?`, `high_recall?`, `keep_raw?`, `max_bytes?`. |
| **`eatlas_collect`** | `crawl.collect` | `destructiveHint: false`, `openWorldHint: true` | Adds `dry_run: bool = false` preview; `seeds: [{url, why}]`, `topic`, `depth: 0|1|2`, `max_urls: 1..40`, `max_bytes: 1..5242880`, `scope`, `out`, `resume?`. |
| **`eatlas_read`** | `paging.read_page(escaped=False)` | `readOnlyHint: true`, `idempotentHint: true` | `{run, source_id?, max_tokens?: 1..4000, cursor?}`. |
| **`eatlas_show`** | `paging.read_page(escaped=False)` | `readOnlyHint: true`, `idempotentHint: true` | `{run, source_id?, block_id?, max_tokens?: 1..4000, cursor?}`. Returns raw `text` \+ optional `display_text`. |
| **`eatlas_check`** | `check.verify_report` | `readOnlyHint: true`, `idempotentHint: true` | `{run, report_path? | report_markdown?, fuzzy?: (0,1]}` (accepts inline Markdown without temp files). |
| **`eatlas_cite`** | `check.find_anchors` | `readOnlyHint: true`, `idempotentHint: true` | `{run, quote}` (eliminates guess-and-check citation loops). |
| **`eatlas_export`** | `pack.load` \+ `render`/`docx_export` | `idempotentHint: true` | `{run, to: "md"|"json"|"docx"}` \-\> returns `{path, kind, bytes}`. |
| **`eatlas_doctor`** | `doctor.diagnose` | `readOnlyHint: true` (when `fix=false`) | `{fix?: bool}`. |

49. **MCP Resources** (strictly confined under `Profile.current().runs` via `setup.in_home()` \+ `storage.directory_path()`):  
    1. `eatlas://runs`, `eatlas://run/{id}/INDEX.md`, `eatlas://run/{id}/MANIFEST.json`, `eatlas://run/{id}/sources/{source_id}.md`.  
50. **Prompt-Injection Safety Annotations:** Attach `_meta: {"untrusted": true, "injection_suspected": <bool>, "content_trust": "untrusted_web_data"}` and `structuredContent.untrusted = true` to every evidence tool/resource response.  
51. **Unified Structured Error Envelope:** Return `isError: true` with `structuredContent`: `{"code": "...", "message": "...", "retryable": false, "next_action": "...", "details": {...}}`.  
52. **Opt-In Registration:** Keep `plugins/evidence-atlas/` skill-only by default if zero-server install is a security invariant, and expose opt-in MCP config generation via `eatlas setup --mcp`.

### **B. CLI Machine-Contract Fixes (`src/evidence_atlas/cli.py`, `errors.py`, `paging.py`)**

53. **1\. \[P0\] Unified `--json` Error Envelope Across ALL Commands (`cli.py:23-48, 267-284, 482, 518, 557, 626`, `errors.py:6-27`):** Add `details: dict[str, Any] | None = None` to `Problem.as_dict()`. Subclass `click.Group`/`click.Command` to catch `UsageError`, `BadParameter`, `ClickException`, `Problem`, `OutputExists`, `ValueError`, and `OSError` at `main()`—emitting `{code, message, retryable, next_action, details}` to `stderr` whenever `--json` is set. Forward `machine` to `_errors(machine)` in `pack`, `_page`, and `export`.  
54. **2\. \[P0\] Wire `exit_status()` into Offline/Stdin `capture` (`cli.py:306-350`):** Exit `3` on `empty`/`size_capped` outcomes to match URL capture and `SKILL.md:28`.  
55. **3\. \[P0\] Return Raw Canonical Text in `show --json` (`cli.py:517-521, 553`):** Stop Markdown-escaping `entries[*].text` when `as_json` is `True` (put escaped text in optional `display_text`), so verbatim quotes copied from `show --json` pass `eatlas check`.  
56. **4\. \[P1\] Fix `_as_json()` Non-TTY `export` Hijack & Add `--format auto|json|text` (`cli.py:56-57, 67, 629-645`):** Make `export` deterministic regardless of `isatty()` and add `eatlas version --json` returning `{name, version, schema_version, parser_version}`.  
57. **5\. \[P1\] Add Schema Introspection, `collect --dry-run`, `check -` (stdin), and Enriched JSON Payloads (`cli.py:66-646`):**  
    1. Add `eatlas schema [evidence|manifest|seeds|cli]` exposing bundled `schemas/*.json` \+ CLI flag/exit-code spec.  
    2. Add `eatlas collect --dry-run --json` and `eatlas check - --run RUN --json`.  
    3. Include `injection_suspected`, `caps_applied`, `diagnostics`/`warnings` in `capture --json` and `collect --json`, and `kind`/`bytes` in `export --json`.  
    4. Sync `capture --max-bytes` (`5_242_880`) with `crawl.Settings.max_bytes` and `schemas/seeds.schema.json`.

### **C. Skills, Plugin Manifests & Prompt-Injection Hygiene**

58. **1\. \[P0\] Fix `allowed-tools` Mismatch (`plugins/evidence-atlas/skills/*/SKILL.md:9`):** Update `allowed-tools: Read` to `Read, Bash(eatlas:*)` (and `Write, WebSearch` for `eatlas-research`), or explicitly document intentional approval gating.  
59. **2\. \[P1\] Bring `eatlas-research/SKILL.md` & `references/` to Full Parity:** Add launcher fallback (`scripts/run.sh`, `scripts/run.ps1`, `python -m evidence_atlas`), clarify that `scripts/run.*` paths are relative to the **skill directory**, add the exit-code table, `eatlas cite`, and `--fuzzy`, fix `references/schema.md:9` cursor-binding documentation (`(evidence hash, source_id, block_id, read|show)` and UTF-8 byte budget), and add a complete 17-code error reference table to `references/errors.md`.  
60. **3\. \[P1\] Cross-Host Plugin & Marketplace Parity:** Add missing `plugins/evidence-atlas/skills/evidence-atlas/agents/openai.yaml`; harmonize `author`, `license`, `repository`, `homepage`, `keywords` across all 4 `plugin.json` manifests; add `suggestedPrompts` to `.antigravity-plugin/plugin.json`; fix `"authentication": "ON_INSTALL"` in `.agents/plugins/marketplace.json:15`; update `docs/roadmap.md:3` (8 agents, 3 marketplaces) and `uninstall.py:35-39` host commands.  
61. **4\. \[P1\] Prompt-Injection Fencing (`render.py:173-215`, `paging.py:128-135`, `anchors.py:18-38`, `cli.py:525-529`):** Move `_NOTICE` and untrusted-content warning to the **top** of `INDEX.md` (before `topic` and the source table); include `injection_suspected` in `read_page()` output; wrap plain-text `read`/`show` excerpts in explicit `<<<BEGIN/END UNTRUSTED EVIDENCE DATA>>>` fences; strip Unicode `Cf` chars and detect `<tool_call>`/`<|im_start|>`/`system prompt` spoofing in `anchors.py`.

## **10\. Tooling, CI/CD & Benchmark Performance \+ Resilience Upgrades**

62. **`tools/skill_scan.py:226-286, 431-497, 619-636`:** Replace per-char Python loop with `_SUSPECT_CHAR = re.compile(r"[^\x20-\x7e\t\r\n]")`; guard `ESCAPE.finditer` on `"\\u" in line or "\\U" in line`; `break` after first match in `DOWNLOAD_EXECUTE`/`ENCODED_PAYLOAD`; gate `BASE64_CANDIDATE` on `len(line) >= BASE64_RUN`; pre-split `tokens` once; walk via `os.scandir`/`os.walk(followlinks=False)`.  
63. **`tools/check_artifacts.py`, `audit_report.py`, `check_release_lock.py`, `determinism_*.py`, `install_smoke.py`, `probe_uv_tool.py`:** Stream SHA-256 with `hashlib.file_digest(f, "sha256")`; parse `audit.json` once and index exceptions by ID (`O(1)`); parallelize `determinism_manifest.py` captures with `ThreadPoolExecutor`; add 3-attempt exponential retry on `uv tool install`; write all outputs (`SHA256SUMS`, JSON reports, manifests) atomically; add `--fix` to `check_release_lock.py`; dynamically read version \+ bundled skill file count from wheel metadata in `install_smoke.py`.  
64. **`.github/workflows/ci.yml`, `release.yml`, `dependabot.yml`:** Add `concurrency: { cancel-in-progress }` for PRs; enable `uv` cache (`enable-cache: true`, `cache-dependency-glob: "uv.lock"`) on `test`/`install-smoke`/`artifacts`; run `ruff` once instead of 12×; build the pure-Python wheel once and pass to `install-smoke`; retry `pip-audit` up to 3× on exit code `2` only; verify `sha256sum -c checksums/SHA256SUMS` before `attest` and `publish` in `release.yml`; group minor/patch updates in `dependabot.yml`.  
65. **`bench/scoring.py`, `bench/run.py`, `bench/perf.py`, `bench/research.py`, `bench/install.py`, `bench/demo.py`, `bench/render.py`, `bench/make_corpus.py`:** Compile boilerplate needles into one alternation regex and pass `disallowed_special=()` to `tiktoken`; parallelize `run_quality()` 44 fixtures with `ThreadPoolExecutor`; index exact blocks in `bench/research.py` and hoist `Origin` server setup outside the 3-depth loop; raise `ThreadingHTTPServer.request_queue_size = 64` and isolate wall-time/RSS measurement via temp file in `bench/perf.py`; scrub host env vars in `bench/install.py`; add `select` timeout \+ FD cleanup in `bench/demo.py`; use atomic writes across all benchmark outputs.

## **11\. Unified Coding-Agent Execution Plan (Step-by-Step PR Sequence)**

---

# **Part IV — `obra/superpowers`\-Style Repo & README Overhaul, Competitive Teardown & Market-Domination Blueprint**

## **17\. Repository & README Overhaul Plan (Modeled on `obra/superpowers`)**

### **Critique-First Diagnosis**

Today, Evidence-Atlas reads and installs like a release-engineering audit repository rather than a frictionless coding-agent product:

* **Nested Plugin Bottleneck:** Nesting the plugin inside `plugins/evidence-atlas/` breaks root-level installers (Goose) and forces subpath hacks or local clones for Antigravity (`agy plugin install ./Evidence-Atlas/plugins/evidence-atlas`) and Devin/Windsurf (`#plugins/evidence-atlas`). In contrast, [obra/superpowers](https://github.com/obra/superpowers) makes **the repository root the plugin root** (`"source": "./"` in [`.claude-plugin/marketplace.json`](https://github.com/obra/superpowers/blob/main/.claude-plugin/marketplace.json)), placing thin harness manifests (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/`, `.antigravity-plugin/`, `.agents/plugins/`) and `skills/` directly at root so every harness accepts the bare repository slug.  
* **README Clutter (\~55% Operational/Dev Detail):** 104 of 196 lines in `README.md` are operational or contributor plumbing: a 13-row QA/compliance table (including 4 "Not supported" rows and shut-down Roo Code) *above* Quick Start, 21 lines of `UNSAFE_PATH`/exit-code-2 uninstall edge cases, raw CI run IDs, and 46 lines of local `.whl`/PowerShell build instructions. By contrast, [obra/superpowers README](https://github.com/obra/superpowers) leads with a plain-English narrative ("How it works"), shows 1-command installs per harness, and pushes all contributor/eval/harness internals into `docs/`.

### **Target Root-Plugin Directory Layout (Before \-\> After)**

Promote the plugin to repo root while keeping Python packaging (`pyproject.toml`, `src/`, `tests/`, `uv.lock`, `requirements-release.txt`) intact:

* **Move to Repo Root:**  
  * `plugins/evidence-atlas/.claude-plugin/plugin.json` \-\> `.claude-plugin/plugin.json`  
  * `plugins/evidence-atlas/.codex-plugin/plugin.json` \-\> `.codex-plugin/plugin.json`  
  * `plugins/evidence-atlas/.antigravity-plugin/plugin.json` \-\> `.antigravity-plugin/plugin.json`  
  * `plugins/evidence-atlas/plugin.json` \-\> `plugin.json`  
  * `plugins/evidence-atlas/skills/` \-\> `skills/` (`evidence-atlas/` and `eatlas-research/`)  
* **Update Marketplaces to Point at Root:**  
  * `.claude-plugin/marketplace.json`: `"source": "./"`  
  * `.agents/plugins/marketplace.json`: `"path": "./"`  
  * `.cursor-plugin/marketplace.json`: `"source": "."`  
* **Split Operational/Dev Docs Out of `README.md` into `docs/`:**  
  * `docs/cli-reference.md` (NEW): manual CLI quick start, `collect --resume`, all flags, and the full `uninstall` / `--purge` / `UNSAFE_PATH` guide.  
  * `docs/security.md` (NEW): security model & threat boundaries (moved from `README.md` L125–132).  
  * `docs/development.md` (NEW): local wheel builds, `--require-hashes`, PowerShell paths, and release checks (moved from `README.md` L142–187).  
  * `docs/agents.md`: keep the full 13-harness install/update/remove matrix here instead of the README.  
* **Exact Code & Test Updates Required for Lockstep Green CI:**  
  * 1\. `pyproject.toml`: Change `[tool.hatch.build.targets.wheel.force-include]` from `"plugins/evidence-atlas/skills" = "evidence_atlas/_bundled_skill"` to `"skills" = "evidence_atlas/_bundled_skill"`.  
  * 2\. `src/evidence_atlas/setup.py`: Update `bundle_files()` fallback path from `module.parents[1] / "plugins" / _APP / "skills"` to `module.parents[1] / "skills"`.  
  * 3\. `tools/skill_scan.py`: Update `DEFAULT_ROOTS` to scan `skills/`, `.claude-plugin/`, `.codex-plugin/`, `.antigravity-plugin/`, `.cursor-plugin/`, `.agents/plugins/`, and root `plugin.json`.  
  * 4\. `tests/test_agent_plugins.py`, `tests/test_distribution_marketplace.py`, `tests/test_distribution_readme.py`: Update `PLUGIN = ROOT`, `source = "./"`, `SCRIPTS = ROOT / "skills" / "evidence-atlas" / "scripts"`, exclude contributor `AGENTS.md` from plugin `ACTIVE_FILES`, and align section-order tests with the streamlined README (keeping absolute PyPI link checks and recorded-output verification intact).

### **Streamlined `README.md` Rewrite Blueprint (\~85–100 Lines Total)**

* **Hero & 10-Second Proof (\~18 lines):** Title \+ 2-sentence problem/fix pitch, CI/MIT badges, the 5-line recorded `quote_mismatch [S1#B4] / [exit 4]` demo block, and *"Runs 100% locally. No model calls, no API keys, no telemetry."*  
* **One-Command Install & Auto-Connect (\~18 lines):** Primary recommended path (`uv tool install evidence-atlas && eatlas setup --yes --mcp` or platform one-liner), plus top 3–4 native plugin one-liners (Claude Code, Codex, Antigravity, Copilot CLI) and a single link to `docs/agents.md` for all other harnesses.  
* **How It Works (\~20 lines):** Plain-English 3-step agent workflow (**1\. Capture** into anchored blocks \-\> **2\. Draft** with verbatim quotes & `[S#B]` anchors \-\> **3\. Verify** automatically via `eatlas check` before delivery).  
* **Supported Agents (\~10 lines):** Clean list of supported harnesses (dropping shut-down Roo Code from the README) linking to `docs/agents.md` and `docs/evidence/agent-plugins.md`.  
* **What's Inside (\~8 lines):** 2 crisp bullets (`evidence-atlas` auto-triggered verification skill; `eatlas-research` bounded multi-source collection skill) \+ `eatlas mcp` server.  
* **Docs & Development (\~10 lines):** Clean links to `docs/cli-reference.md`, `docs/agents.md`, `docs/security.md`, `bench/README.md`, `docs/development.md`, `CONTRIBUTING.md`, and `LICENSE`.

### **Safety & Robustness Guardrails for the Simplified UX**

* **Intentional Security Divergence from `obra/superpowers`:** Unlike `obra/superpowers`, which runs a `SessionStart` shell hook ([`hooks/run-hook.cmd`](https://github.com/obra/superpowers/blob/main/hooks/run-hook.cmd)), **keep `ACTIVE_KEYS` / `ACTIVE_FILES` empty** (`tests/test_agent_plugins.py`) so Evidence-Atlas plugins never execute shell code automatically on session start.  
* **No Unpinned `curl | sh` Inside Skills:** Keep `skills/evidence-atlas/scripts/run.sh` and `run.ps1` strictly offline (emitting `CLI_MISSING` with pinned install guidance). Any optional standalone `install.sh` / `install.ps1` release asset must be SHA-256 verified and live only in GitHub Releases, never inside skill folders.  
* **Duplicate-Skill Detection:** Extend `eatlas doctor` and `eatlas setup` to detect existing native plugin caches (e.g., `~/.claude/plugins/cache/evidence-atlas`) and warn rather than creating duplicate skills.

## **18\. 2025–2026 Competitive Landscape & White-Space Matrix**

Web research across 9 leading 2025–2026 AI crawling, document-conversion, and research MCP tools proves that **extraction has been commoditized, while local, deterministic, verifiable evidence remains completely uncontested:**

| Tool / Competitor | Primary Role & MCP Support | Local vs. Cloud / API Key | Deterministic Anchored Blocks | Verbatim & Claim Verification | Prompt-Injection Defense | Offline Reproducibility |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| [**Firecrawl**](https://docs.firecrawl.dev/mcp-server) | Cloud crawler/scraper \+ `firecrawl-mcp-server` | Cloud API key (paid credits; heavy self-host) | No | No | No | No |
| [**Crawl4AI**](https://docs.crawl4ai.com/) | Open-source async Python LLM crawler (Playwright) | Local (heavy browser stack) | No | No | No | Partial |
| [**Jina Reader / MCP**](https://github.com/jina-ai/MCP) | Cloud URL-to-Markdown (`r.jina.ai`) \+ MCP | Cloud API key (rate-limited free tier) | No | No | No | No |
| [**Tavily**](https://docs.tavily.com/documentation/mcp) | Cloud AI search \+ extract API \+ `tavily-mcp` | Cloud API key (paid) | No | No | No | No |
| [**Exa**](https://exa.ai/mcp/) | Neural web search \+ contents API \+ `exa-mcp-server` | Cloud API key (paid) | No | No | No | No |
| [**Apify MCP**](https://docs.apify.com/mcp) | Cloud Actor marketplace \+ MCP | Cloud API key (paid compute) | No | No | No | No |
| [**Scrapling**](https://scrapling.readthedocs.io/en/latest/ai/mcp-server.html) | Adaptive anti-bot Python scraper \+ MCP | Local (Python \+ stealth browser) | No | No | No | Partial |
| [**Docling**](https://github.com/docling-project/docling) | MIT layout-aware PDF/DOCX/HTML parser (IBM) | Local (heavy \~1 GB ML models) | Partial (doc tree) | No | No | Yes |
| [**MarkItDown**](https://github.com/microsoft/markitdown) | Lightweight file-to-Markdown converter (Microsoft) | Local (Python) | No | No | No | Yes |
| **Evidence-Atlas (Target)** | **Local-first anchored capture \+ citation verifier \+ MCP** | **100% Local, Zero API Keys** | **Yes (`[S#B#]`)** | **Yes (Exact \+ Hybrid NLI)** | **Yes (Structural \+ Defang)** | **Yes (100% Deterministic)** |

**Strategic Positioning:** Do **not** compete with Firecrawl/Tavily/Exa as "another search/scrape API." Own the uncontested category: **the open-source, local-first, cryptographically verifiable Evidence & Citation Layer for AI Agents.**

## **19\. Out-of-the-Box Market-Domination Upgrades (Ranked Top 10 \+ Stress-Tests)**

### **Critique-First Reality Check: 3 Structural Traps to Avoid**

* **Zero-Bloat vs. Swiss-Army-Knife Trap:** Bundling Playwright, PDF layout ML models, and local NLI weights into core `evidence-atlas` would destroy its sub-second startup. Every heavy capability **must** live behind PEP 508 optional extras (`evidence-atlas[browser]`, `[pdf]`, `[verify-nli]`, `[archive]`, `[media]`) with lazy imports.  
* **Non-Repudiation Myth in Web Provenance:** Signing a local capture with Ed25519 or WACZ proves *integrity since capture* and *collector identity*—not that the remote server served those bytes (as Webrecorder's [WACZ Signing Spec](https://github.com/webrecorder/wacz-auth-spec/blob/main/spec.md) explicitly notes). Frame signed packs honestly as *tamper-evident chain-of-custody*.  
* **Late-2026 Ecosystem & Licensing Landmines:**  
  * **Smithery's MCP proxy shut down on October 31, 2026** ([Apideck MCP Directory Audit](https://www.apideck.com/blog/mcp-server-directories))—anchor distribution on the [Official MCP Registry](https://modelcontextprotocol.io/registry/about) (53,541 servers) and [Glama](https://glama.ai/) (`glama.json`).  
  * **PyMuPDF / PyMuPDF4LLM is AGPL-3.0** ([Nutrient Benchmark](https://www.nutrient.io/blog/docling-alternatives/))—never make it a default dependency in an MIT package.

### **Ranked Top 10 Market-Domination Upgrades (3 Execution Waves)**

| Rank | Upgrade | Wave / Extra | Core Value & Differentiation | Key Trade-off / Guardrail |
| :---- | :---- | :---- | :---- | :---- |
| **1** | **Official MCP Registry \+ Native [`llms.txt`](https://llmstxt.org/) v2.1 Discovery** | Wave 1 (Core) | Publish `server.json` to [Official MCP Registry](https://modelcontextprotocol.io/registry/about) \+ `glama.json` to [Glama](https://glama.ai/) \+ Cursor Marketplace. Auto-negotiate HTTP `Link: rel="alternate"; type="text/markdown"` and `/llms.txt` before parsing noisy HTML. | Record `capture_mode: "llms_md" | "html_static"` and offer `--strict-html` when `.md` mirrors may drift from live HTML. |
| **2** | **CI/CD Citation Gatekeeper (`eatlas-check-action`)** | Wave 1 (Action) | Offline GitHub Action running `eatlas check --ci --format sarif` on PRs touching `docs/**` or `*.md`—blocks hallucinated AI citations in PRs in \<5s with inline SARIF annotations. | Keep normalization transparent so minor punctuation never causes false CI failures. |
| **3** | **Immutable Code & Structured Data Anchors** | Wave 1 (Core) | Auto-resolve mutable GitHub `main` URLs to immutable 40-char commit SHAs ([GitHub Permanent Links](https://docs.github.com/en/repositories/working-with-files/using-files/getting-permanent-links-to-files)) with `[S1#L42-L58]` anchors, plus JSON Pointer (`[S1#json:/p99]`) and CSV (`[S1#csv:R14C3]`) anchors. | Support local git paths \+ optional `GITHUB_TOKEN` (unauthenticated GitHub REST is capped at 60 req/hr). |
| **4** | **Two-Tier Hybrid Paraphrase & Numeric Verifier** | Wave 2 (Core \+ `[verify-nli]`) | **Tier 1 (0 MB ML, \<1ms):** Deterministic numeric/currency/date/unit/negation consistency checker against `[S#B#]`. **Tier 2 (`[verify-nli]`):** Local MIT [**LettuceDetect**](https://arxiv.org/html/2502.17125v1) (ModernBERT 150M, 79.22% F1 on RAGTruth, span-level) \+ optional Ollama [`bespoke-minicheck:7b`](https://ollama.com/library/bespoke-minicheck:7b). | Never mix probabilistic NLI warnings with deterministic failures; emit `EXACT_MATCH | NUMERIC_CONFLICT | NLI_SUPPORTED | NLI_UNSUPPORTED_SPAN`. Note `Bespoke-MiniCheck-7B` commercial license restriction. |
| **5** | **Layout-Anchored PDF & arXiv Capture (`[S1#P4-B2]`)** | Wave 2 (`[pdf]`) | Permissive born-digital PDF extractor with page+block anchors & bounding boxes `[x0,y0,x1,y1]`; auto-prefer `arxiv.org/html/...` for arXiv papers; opt-in MIT [**Docling**](https://github.com/docling-project/docling) (`[pdf-layout]`, 0.93 TEDS table accuracy per [Nutrient](https://www.nutrient.io/blog/docling-alternatives/)). | Avoid AGPL PyMuPDF by default; flag scanned PDFs as `ocr_required` instead of emitting garbage. |
| **6** | **Conditional `render_required` SPA Fallback** | Wave 2 (`[browser]`) | Keep static HTTP (\<150ms) as default; invoke Apache-2.0 [**Patchright**](https://scrapfly.io/blog/posts/patchright-web-scraping) only when heuristics detect `render_required` (React/Next.js CSR shells) or `--render=auto`. | [Scrapfly Nov 2026 benchmarks](https://scrapfly.io/blog/posts/patchright-web-scraping) show 403s still occur on Cloudflare/DataDome/Akamai—position strictly as SPA hydration fallback, not anti-bot evasion. |
| **7** | **Live Evidence Diffing & Wayback/Memento Fallback** | Wave 2 (Core) | `eatlas diff` re-fetches via `ETag`/`If-Modified-Since` and diffs *only cited blocks* (`UNCHANGED`, `BLOCK_MODIFIED`, `BLOCK_DELETED`, `HTTP_404_ROTTED`), with `--fallback=wayback` via [Wayback CDX API](https://archive.org/help/wayback_api.php) & RFC 7089 [Memento](https://http.dev/memento-datetime). | Scope diffs strictly to referenced block hashes to avoid ad/timestamp noise; rate-limit Wayback batch queries. |
| **8** | **Tamper-Evident Signed Packs (WACZ 1.2 \+ Sigstore)** | Wave 3 (`[archive]`) | `eatlas pack --sign` emits Merkle-hashed block manifest \+ optional [WACZ 1.2.0](https://specs.webrecorder.net/wacz/1.2.0/) archive signed via offline Ed25519 or [Sigstore in-toto bundle](https://docs.sigstore.dev/about/bundle/) \+ RFC 3161 timestamp. | Skip C2PA-in-WARC until [IIPC \#120](https://github.com/iipc/warc-specifications/issues/120) / [C2PA 2.5](https://spec.c2pa.org/specifications/specifications/2.5/specs/C2PA_Specification.html) ratifies an official embedding standard. |
| **9** | **Timestamped Media Transcript Anchors (`[S1#T04:12]`)** | Wave 3 (`[media]`) | Capture timestamped YouTube/podcast transcripts via [`youtube-transcript-api`](https://github.com/jdepoix/youtube-transcript-api) (or local `faster-whisper`) into deep-linked `[S1#T04:12-04:45]` blocks. | YouTube blocks datacenter IPs ([TranscriptFetch](https://transcriptfetch.com/blog/fetch-youtube-transcripts-python)); tag `transcript_source` (`manual_captions | auto_generated | local_whisper`) to calibrate quote strictness. |
| **10** | **Local Claim-to-Anchor Conflict Graph (`eatlas audit`)** | Wave 3 (Core SQLite) | Index all runs, claims, numbers, and dates in local SQLite (`atlas.db`) to flag cross-source numeric/date contradictions and uncited assertions across a project. | Scope v1 to high-precision unit+entity heuristics surfaced as review warnings rather than hard CI failures. |

## **20\. Final Wave Execution Plan (PRs 13–16)**

Continue cleanly after PRs 1–12 (Sections 11 & 16):

* **13\. PR 13 — `obra/superpowers`\-Style Root-Plugin Restructure & README Overhaul:** Promote `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.antigravity-plugin/plugin.json`, `plugin.json`, and `skills/` to repo root; update marketplace manifests, `pyproject.toml`, `setup.py`, `tools/skill_scan.py`, and plugin/README tests; split `docs/cli-reference.md`, `docs/security.md`, and `docs/development.md` out of `README.md`; add duplicate-skill detection in `doctor.py`/`setup.py`.  
* **14\. PR 14 — Wave 1 Market Moat (Zero-Bloat Core):** Add `server.json` ([Official MCP Registry](https://modelcontextprotocol.io/registry/about)) \+ `glama.json` \+ Cursor Marketplace submission assets; add native [**`llms.txt`](https://llmstxt.org/)** v2.1 HTTP `Link` header & `.md` negotiation in `fetch.py`; add GitHub commit-SHA \+ JSON Pointer \+ CSV anchors; ship `eatlas-check-action` with `--format sarif` for CI PR gating.  
* **15\. PR 15 — Wave 2 Optional Extras (`[verify-nli]`, `[pdf]`, `[browser]`, `eatlas diff`):** Add Tier-1 deterministic numeric/date/negation consistency checker in `check.py` \+ optional MIT LettuceDetect `[verify-nli]`; add `[pdf]` layout-anchored PDF \+ arXiv HTML preference \+ optional Docling; add `[browser]` conditional Patchright `render_required` fallback; add `eatlas diff` with Wayback/Memento fallback.  
* **16\. PR 16 — Wave 3 Compliance & Compounding Ledger (`[archive]`, `[media]`, `eatlas audit`):** Add `eatlas pack --sign` (Merkle manifest \+ WACZ 1.2 \+ Ed25519/Sigstore), `[media]` timestamped transcript anchors (`[S1#T04:12]`), and SQLite `eatlas audit --conflicts` cross-source contradiction detection.

Execute these 7 self-contained PRs in order, running `uv run --locked pytest -q -W error` and `uv run --locked ruff check .` after each:

66. **1\. PR 1 — Critical Correctness & Security Fixes:** `check.py` (unclosed `<!--`, backtick fusion, trailing punctuation), `robots.py` (group bleed), `frontier.py`/`crawl.py` (`seeds-only` redirect escape \+ `encoded=True`), `html_capture.py` (exclude hidden text, CSS parser, `<blockquote><p>`, 4-tier fallback), `anchors.py` (strip Unicode `Cf`), `decode.py` (strict UTF-8 before `cp1252` \+ WHATWG allowlist), `http_body.py` (raw deflate \+ `x-gzip`).  
67. **2\. PR 2 — Crash-Safe State, Transactions & Self-Healing:** `setup.py` (write-before-manifest \+ rollback log), `uninstall.py` (locked pre-verify \+ two-phase staged delete), `doctor.py` (manifest reconstruction, prune unknown keys, `pack.rebuild()` on derived drift, orphan `.eatlas-*` GC, Windows reparse check), `pack.py` (`staging_parent` validation, stale `sources/*.md` cleanup, bounded `load()`), `crawl.py` (per-URL wave isolation, `run.json.bak`, self-healing resume), `storage.py` (parent-dir `fsync`, ancestor symlink policy).  
68. **3\. PR 3 — Core Algorithmic & Performance Upgrades:** `paging.py` (LRU/raw-JSON load \+ `O(N)` cumulative byte scan \+ boundary-safe escaping), `check.py` (lazy normalization \+ token inverted index \+ `SequenceMatcher.set_seq1`), `html_capture.py` (single-pass top-down DFS \+ `_trafilatura_roots` cursor/index), `crawl.py` (async `to_thread` I/O \+ compact Rust JSON), `pack.py`/`render.py` (single-pass render \+ estimate cache), `robots.py` (exact dict \+ prefix trie), `fetch.py` (retry with jitter \+ circuit breaker \+ `robots_failure` TTL).  
69. **4\. PR 4 — CLI Machine-Contract & Prompt-Injection Hardening:** `cli.py` \+ `errors.py` (unified JSON stderr envelope \+ `details`, offline `capture` exit status, raw `show --json`, deterministic `export`, `eatlas schema`, `collect --dry-run`, `check -`, enriched JSON outputs, `max_bytes` alignment), `render.py`/`paging.py` (top `INDEX.md` notice, `injection_suspected` propagation, untrusted fences), `schemas/seeds.schema.json`.  
70. **5\. PR 5 — Zero-Dependency MCP Server (`eatlas mcp`) & Cross-Host Plugin Parity:** `src/evidence_atlas/mcp_server.py` \+ `cli.py` (`eatlas mcp`), `SKILL.md` (`allowed-tools`, launcher fallback, exit codes, `cite`/`--fuzzy`), `references/errors.md` \+ `schema.md`, `evidence-atlas/agents/openai.yaml`, 4 `plugin.json` & 3 `marketplace.json` parity, `run.sh`/`run.ps1` fixes.  
71. **6\. PR 6 — Release Blockers, Security Scanner & CI/CD Hardening:** Dynamic version/skill counts in `tools/install_smoke.py` \+ `ci.yml` \+ `tests/test_m5_*.py`, `--no-build-isolation` \+ `sha256sum -c` \+ `skill_scan --installed` in `release.yml`, `tools/skill_scan.py` bypass fixes \+ speedups, `ci.yml` concurrency/caching, `dependabot.yml` groups, `pyproject.toml` dependency ranges.  
72. **7\. PR 7 — Benchmarks & Missing Regression Tests:** `bench/research.py` (`report.md` outside `run/`, server hoist), `bench/make_corpus.py` (fix odd/even `docs` sidebars \+ regenerate corpus), `bench/scoring.py`/`perf.py`/`run.py`/`demo.py`/`install.py`/`render.py` speedups & resilience, plus new tests in `tests/test_m2_fetch.py` (`http_body.py` deflate/bomb/corrupt coverage), `tests/test_m4_bench_corpus.py` (reverse chrome check), and `tests/test_mcp_server.py`.