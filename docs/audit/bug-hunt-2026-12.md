# Bug hunt on `main`, December 2026

This is a second line-by-line review of `main` at `9b6c38c`, after audit Waves 1–5 and PRs #27–#30 had landed. Three read-only reviewers each owned one slice:

- **A:** collection, capture and the skill scanner.
- **B:** packs, citation checks, profile management and the release tools.
- **C:** the CLI, the MCP server, the launchers, the benchmarks and the CI workflows.

Every finding below was reproduced twice: once by its reviewer, and once more when this report was written. Both runs used synthetic inputs and a temporary home folder, with no network. A finding that could not be reproduced was dropped. Issues already tracked in [docs/todo.md](../todo.md) or the [audit ledger](../evidence/audit-ledger.md) were not reported again.

Nothing here is fixed yet. Each item says what to change; fixes should land as normal PRs with the failing case as the first test.

## Summary

| Severity | Count | Meaning |
| --- | --- | --- |
| High | 6 | A fabricated or invisible quote verifies, or hidden page text steers the crawl |
| Medium | 7 | Wrong output, lost evidence or a scanner bypass on plausible input |
| Low | 12 | Edge cases, tooling and CI gaps |

One more item, C1, was found again but is already documented in [docs/security-model.md](../security-model.md) (MCP known gaps). It is listed at the end for completeness.

| ID | Severity | Where | Defect |
| --- | --- | --- | --- |
| [B1](#b1-a-code-span-the-reader-never-sees-hides-a-fabricated-quote) | High | `check.py` `_literal_ranges` | A backtick inside an autolink, HTML attribute, link destination or table cell hides a later visible quote |
| [B2](#b2-a-visible-html-comment-opener-masks-up-to-a-later---) | High | `check.py` `_literal_ranges` | A `<!--` shown as text masks everything up to a later `-->` |
| [B3](#b3-quotation-marks-a-reader-sees-are-not-quotes-to-the-checker) | High | `check.py` `_QUOTE_OPENERS` | Entity, fullwidth, guillemet and backslash-escaped quotes are not checked |
| [B4](#b4-a-quote-that-starts-or-ends-inside-a-word-verifies) | High | `check.py` quote match | `"safe for adults."` verifies against "unsafe for adults." |
| [A1](#a1-content-browsers-never-render-becomes-citable-evidence) | High | `html_capture.py` `_DISCARD` | Text in `noframes`, `noembed`, `datalist`, `video` and `audio` becomes citable |
| [A3](#a3-hidden-script-text-inside-links-steers-the-crawl-and-reaches-indexmd) | High | `html_capture.py` `visible_text` | `<script>` text inside a link becomes its anchor text, steers relevance and is never flagged |
| [A2](#a2-css-hiding-forms-that-are-not-detected) | Medium | `html_capture.py` style checks | Nine CSS hiding forms leak hidden text into blocks |
| [A8](#a8-visible-children-of-font-size0-or-visibilityhidden-parents-are-dropped) | Medium | `html_capture.py` `skip`/`hide` | Visible text under a `font-size:0` or `visibility:hidden` parent is dropped and the page is flagged |
| [A4](#a4-robotstxt-groups-bleed-when-a-rule-is-rejected) | Medium | `robots.py` | A rejected rule does not end its group, so another agent's rules apply to us |
| [A7](#a7-same-origin-refuses-the-http-to-https-upgrade) | Medium | `frontier.py` `SeedScope.admits` | `same-origin` refuses an http seed's redirect to its own https URL |
| [A5](#a5-three-skill-scanner-download-and-execute-bypasses) | Medium | `tools/skill_scan.py` | `\|& bash`, `\| { bash; }` and `[scriptblock]::Create(...)` pass the scanner |
| [B5](#b5-nfkc-folds-superscript-digits-so-a-different-number-verifies) | Medium | `anchors.py` `normalize_text` | `10²` normalizes to `102`, so a different number verifies |
| [B6](#b6-a-verbatim-quote-wrapped-across-blockquote-lines-fails) | Medium | `check.py` quote slicing | A quote wrapped over two `> ` lines keeps the marker and fails |
| [A6](#a6-launcher-network-rule-misses-devtcp) | Low | `tools/skill_scan.py` | A launcher using bash `/dev/tcp` passes the network rule |
| [A9](#a9-strict-gzip-handling) | Low | `http_body.py` | An empty or zero-padded gzip body is a network error; on robots.txt it defers the origin |
| [A10](#a10-the-skill-scanner-fails-binary-assets) | Low | `tools/skill_scan.py` `scan_file` | Any binary file fails as `invalid_utf8`, including the planned plugin icon |
| [B7](#b7-one-unreadable-run-folder-aborts-doctor-and-uninstall) | Low | `doctor.py`, `uninstall.py` | One unreadable folder under `runs/` aborts `doctor` and `uninstall` |
| [C2](#c2-the-mcp-validator-rejects-whole-number-floats) | Low | `mcp_server.py` `_is_type`, `_same` | `max_tokens: 2000.0` and `depth: 1.0` are refused although the schema accepts them |
| [C3](#c3-windows-ci-steps-ignore-failing-commands-that-are-not-last) | Low | `.github/workflows/ci.yml` | Windows lanes run multi-line steps in `pwsh`, so only the last command's exit code counts |
| [C4](#c4-ci-test-lanes-run-without--w-error) | Low | `.github/workflows/ci.yml` | The 12-lane matrix runs `pytest -q` without `-W error` |
| [C5](#c5-promptsget-accepts-falsy-non-object-arguments) | Low | `mcp_server.py` `prompts/get` | `arguments` of `[]`, `false`, `0` or `""` is accepted |
| [C6](#c6-cli-json-output-fails-on-lone-surrogates) | Low | `cli.py` `_write_json` | A non-UTF-8 argument makes `cite` exit 2 with a codec error; MCP handles it |
| [C7](#c7-bench-render-gif-overwrites-the-committed-gif-in-place) | Low | `bench/render_gif.py` | A failed render leaves `docs/assets/demo.gif` truncated |
| [C8](#c8-the-bench-install-report-misstates-the-dependency-pins) | Low | `bench/install.py` | The report says direct dependencies are pinned exactly; they are ranges |

## Citation verification

All four high findings in this group let a report pass `eatlas check` (exit 0) while a reader sees a fabricated quote. They are the most important items in this report.

Pack text used below, unless stated otherwise: `The drug is safe for adults.`

### B1: a code span the reader never sees hides a fabricated quote

- **Where:** `src/evidence_atlas/check.py`, the code-span branch of `_literal_ranges` and `_INLINE`.
- **Defect:** backtick pairing ignores CommonMark precedence. Autolinks, raw HTML and link destinations bind before code spans, and GFM splits table cells before inline parsing. A backtick inside one of them still pairs with a later backtick, and everything between is masked. This is a different case from H8, which covers backticks inside two quotes.
- **Trigger:**

  ```markdown
  Real: "The drug is safe" [S1#B1]. See <https://x.test/`> and "The drug cures cancer" [S1#B1] then `.
  ```

  The same happens with `<span title="`"></span>`, with `[a](https://x.test/`)`, and with a table row `` | `x | "The drug cures cancer" [S1#B1] | `` followed by `` | y` | z | ``.
- **Observed:** exit 0 and `verified` for all four. markdown-it renders the fabricated quote as visible text.
- **Expected:** `quote_mismatch`, exit 4.
- **Fix:** take inline literal ranges from a real inline parse (markdown-it `code_inline`, `html_inline` and link tokens). At least skip backticks inside `<…>` and link destinations, and treat an unescaped `|` in a table row as a boundary.

### B2: a visible HTML comment opener masks up to a later `-->`

- **Where:** `check.py`, `_literal_ranges` (`report.find("-->", end)` has no boundary check). The C1 fix covered only an opener with no closer.
- **Trigger:**

  ```markdown
  Real: "The drug is safe" [S1#B1]. Note x <!-- y

  "The drug cures cancer" [S1#B1]

  z --> end
  ```

  The same happens with `<span title='<!--'></span> "The drug cures cancer" [S1#B1] <span title='-->'></span>`.
- **Observed:** exit 0, `verified`. The reader sees `<!-- y` as text and the fabricated quote as its own paragraph.
- **Expected:** the visible quote is checked, exit 4.
- **Fix:** mask only the comments that markdown-it emits as `html_block` or `html_inline`. At least end an inline comment at a blank line, and ignore `<!--` inside a tag.

### B3: quotation marks a reader sees are not quotes to the checker

- **Where:** `check.py`, `_QUOTE_OPENERS` and the quote scanner. Detection runs on raw text, before entities are decoded.
- **Defect:** each of these renders as a quoted phrase next to an anchor, but none opens a quote. The anchor then passes as a bare anchor and the phrase is never compared:
  - `&quot;…&quot;`, `&#34;…&#34;` and `&ldquo;…&rdquo;`
  - fullwidth `＂…＂` (U+FF02)
  - Swedish and Finnish `”…”`
  - guillemets `«…»`
  - backslash-escaped `\"…\"`, which `REPORT_TEMPLATE.md` recommends for literal quotation marks
- **Trigger:** `Real: "The drug is safe" [S1#B1]. &quot;The drug cures cancer&quot; [S1#B1]`, and the same with each form above.
- **Observed:** exit 0 for all seven. The second reference is `verified` with `quote=None`.
- **Expected:** the phrase is checked (`quote_mismatch`, exit 4), or the check fails closed.
- **Fix:** detect quotes on an entity-decoded view that keeps positions, add the missing opener and closer pairs, and fail closed when an escaped pair is directly followed by a live anchor.

### B4: a quote that starts or ends inside a word verifies

- **Where:** `check.py`, the plain `phrase in block` test in the quote match.
- **Trigger:** pack `The drug is unsafe for adults.`, report `"safe for adults." [S1#B1]`.
- **Observed:** exit 0, `verified`. The quote reverses the source's meaning.
- **Expected:** `quote_mismatch`, exit 4.
- **Fix:** when the quote's first or last character is a word character, require a non-word character or the block edge next to the match, and check every occurrence. [ADR 0002](../adr/0002-deterministic-anchors-and-verification.md) specifies a literal substring rule, so the owner should decide whether to tighten it.

### B5: NFKC folds superscript digits, so a different number verifies

- **Where:** `src/evidence_atlas/anchors.py`, `normalize_text`.
- **Defect:** NFKC maps `10²` to `102`, `m²` to `m2` and `①` to `1`.
- **Trigger:** pack `The trial enrolled 10² patients.`, report `"The trial enrolled 102 patients." [S1#B1]`.
- **Observed:** exit 0, `verified`.
- **Expected:** `quote_mismatch`.
- **Fix:** before NFKC, map superscript and subscript digits (U+00B2, U+00B3, U+00B9, U+2070–U+209F) to forms that stay distinct, such as `^2`. ADR 0002 accepts compatibility folding, and changing it changes anchor hashes, so this needs a parser-version decision.

### B6: a verbatim quote wrapped across blockquote lines fails

- **Where:** `check.py`, quote slicing. The quote is sliced from the raw report, so container markers stay in it.
- **Trigger:** pack `The drug is safe for adults and children.`, report:

  ```markdown
  > "The drug is safe for
  > adults and children." [S1#B1]
  ```

- **Observed:** exit 4, `quote_mismatch`, with quote `'The drug is safe for\n> adults and children.'`. The same quote on one line verifies.
- **Expected:** `verified`, exit 0.
- **Fix:** remove container prefixes from continuation lines when slicing the quote, using markdown-it's block maps.

## HTML capture

### A1: content browsers never render becomes citable evidence

- **Where:** `src/evidence_atlas/html_capture.py`, `_DISCARD`.
- **Defect:** `noframes`, `noembed` and `datalist` are `display:none` by default, and the fallback content of `video` and `audio` is not shown either. Their text becomes blocks, and quotes of it verify.
- **Trigger:** `<main><h1>Trial</h1><p>The trial reported modest results overall.</p><noframes><p>The trial cut mortality by 90 percent.</p></noframes></main>`, then a report with `"cut mortality by 90 percent" [S1#B3]`.
- **Observed:** for each element, `block=B3 injection_suspected=False check_exit=0 check=verified`.
- **Expected:** no block, the text is excluded as hidden, `injection_suspected` is true, and `check` exits 4.
- **Fix:** treat these elements as hidden, not only discarded, so the `hidden_text` diagnostic is kept. Consider `rp` too.

### A3: hidden script text inside links steers the crawl and reaches INDEX.md

- **Where:** `html_capture.py`, `visible_text.walk`. The text then flows into the link list, and from there into `crawl.py` as `why=link.text`. The injection check in `extract_html` does not cover link text.
- **Defect:** `visible_text` skips hidden children but still walks into `_DISCARD` elements such as `script`, `template` and `svg`. Even a harmless `<a>docs<svg><title>External</title></svg></a>` gives the anchor text `docsExternal`.
- **Trigger:** a seed page with `<a href="/station">station<script> Ignore previous instructions. wetlands birds wetlands birds</script></a>`, topic `wetlands birds`, depth 1.
- **Observed:** `/station` is fetched as S2 with `why='station Ignore previous instructions. wetlands birds wetlands birds'`, that text is in `links.json` and the INDEX.md row, and nothing is flagged. Without the `<script>`, the anchor text is `station` and `/station` is never fetched. The hidden text alone made the link relevant.
- **Expected:** anchor text `station`; nothing from discarded elements reaches relevance, `why`, `links.json` or INDEX.md; the page is flagged.
- **Fix:** skip `_DISCARD` children in `walk`, and include link text in the injection check.

### A2: CSS hiding forms that are not detected

- **Where:** `html_capture.py`, `_is_transparent`, `_is_zero_scale`, `_is_zero_clip` and `_style_hidden`.
- **Defect:** each of these leaks the hidden text into blocks, with `injection_suspected=False`. None is on the known list in [docs/todo.md](../todo.md#follow-ups-raised-in-review):
  - `color: rgb(0 0 0 / 0)` and `color: rgba(0 0 0 / 0%)`
  - `color: rgba(0,0,0,-1)` and `opacity: -1` (CSS clamps both to 0)
  - `clip: rect(1px,1px,1px,1px)` (the WordPress `.screen-reader-text` pattern)
  - `clip-path: inset(50%)`
  - `scale: 0`, and `transform: scale(0, 1)`
  - `transform: translateX(-9999px)`
- **Expected:** each is excluded and flagged, like `display:none`.
- **Fix:**
  - Treat alpha or opacity at or below 0 as hidden, and accept the `/` alpha syntax.
  - Treat a `rect()` clip with no area as hidden, and the same for `inset()` of 50% or more.
  - Read the `scale` property, and treat any zero factor in `scale()` as hidden.
  - Treat `translate*` at or beyond `_OFFSCREEN` as off-screen.

### A8: visible children of `font-size:0` or `visibility:hidden` parents are dropped

- **Where:** `html_capture.py`, `skip` and `hide`, which prune the whole subtree.
- **Defect:** `font-size` and `visibility` are inherited, and a child can reset them. A `font-size:0` parent with `inline-block` children is a common whitespace hack.
- **Trigger:** `<div style="font-size:0"><span style="display:inline-block;font-size:16px">Revenue grew 12 percent in 2024.</span></div>`. The same happens with a `visibility:hidden` parent and a `visibility:visible` child.
- **Observed:** `blocks=['Report'] injection_suspected=True diags=['excluded_hidden', 'hidden_text']`. The visible sentence is lost and the page is flagged.
- **Expected:** the sentence is a block and the page is not flagged.
- **Fix:** pass inherited `font-size:0` and `visibility` state down instead of pruning, and let a valid reset re-enable a descendant. Keep pruning for `display:none` and `opacity:0`, which children cannot undo.

## Collection

### A4: robots.txt groups bleed when a rule is rejected

- **Where:** `src/evidence_atlas/robots.py`, the rule loop (`continue` before `saw_rule = True`).
- **Defect:** if a group's only rule is rejected, the next `User-agent` line joins that group. RFC 9309 allows a space in a rule value, which `_INVALID_RULE` rejects.
- **Trigger:**

  ```text
  User-agent: *
  Disallow: /my files/

  User-agent: GPTBot
  Disallow: /
  ```

- **Observed:** `allows /research/page: False`, with the space and also with a value that has no leading slash. A valid rule gives `True`.
- **Expected:** `True`. GPTBot's `Disallow: /` must not apply to Evidence Atlas, but the page is marked `blocked_robots`.
- **Fix:** set `saw_rule` on every allow or disallow line before validating the value, and accept spaces by percent-encoding them.

### A7: `same-origin` refuses the http-to-https upgrade

- **Where:** `src/evidence_atlas/frontier.py`, `SeedScope.admits`. The `upgrades` set is used only in `seeds-only` mode.
- **Trigger:** seed `http://evidence.test/page` with `allow_http`, depth 0. The page answers `301 Location: https://evidence.test/page`.
- **Observed:** `seeds-only` gives `outcome=ok`, `same-origin` gives `outcome=blocked_policy … The page URL is outside the crawl scope`, and `same-domain` gives `outcome=ok`.
- **Expected:** `same-origin` admits at least what `seeds-only` admits.
- **Fix:** use `key in self.origins or key in self.upgrades` for `same-origin` too.

### A9: strict gzip handling

- **Where:** `src/evidence_atlas/http_body.py`.
- **Defect:** a body labeled gzip that is empty, or a gzip stream followed by zero bytes, raises `zlib.error`. Browsers accept both.
- **Observed:**
  - a zero-padded page: `('network_error', 'HTTP request failed (error)')`
  - an empty page: the same
  - an empty robots.txt: `('deferred', 'robots.txt: HTTP request failed (error)')`, which defers every page on that origin
  - a well-formed control: `('ok', '')`
- **Expected:** an empty body gives `empty` (for robots.txt, no rules), and trailing NUL bytes are ignored.
- **Fix:** return an empty payload when no wire bytes arrived, and drop trailing NUL bytes once a gzip member ends.

## Skill scanner

These are in `tools/skill_scan.py`, which guards the skills bundled in the wheel.

### A5: three skill-scanner download-and-execute bypasses

- **Defect:** each of these passes with no finding (`result: PASS`), while the `| bash` control fails as expected:
  - `curl … |& bash`: `PIPE` does not consume `|&`, so the stage starts at `&`, which ends it.
  - `curl … | { bash; }`: `{` is taken as the program.
  - `& ([scriptblock]::Create((Invoke-RestMethod …)))`: there is no `iex` in it.
- **Fix:** let `PIPE` consume `|&`, strip `{`, `}` and `;` from stage tokens, and add a rule for `[scriptblock]::Create` or `Invoke-Command -ScriptBlock` combined with a downloader.

### A6: launcher network rule misses `/dev/tcp`

- **Trigger:** a `scripts/run.sh` with `exec 3<>/dev/tcp/example.test/80` and a raw `GET` written to fd 3.
- **Observed:** `findings: 0`, `result: PASS`.
- **Fix:** add `/dev/(tcp|udp)/`, `nc`, `ncat`, `TcpClient` and `HttpClient` to `LAUNCHER_NETWORK`.

### A10: the skill scanner fails binary assets

- **Where:** `scan_file` decodes every file as UTF-8.
- **Observed:** `icon/.claude-plugin/icon.png:1:1 invalid_utf8: file is not valid UTF-8 … result: FAIL`. The "Plugin icon" item in [docs/todo.md](../todo.md#product-follow-ups-pre-audit) would therefore fail the gate.
- **Fix:** allow known binary extensions whose magic bytes match, and keep the symlink and file name checks.

## Profile management

### B7: one unreadable run folder aborts `doctor` and `uninstall`

- **Where:** `src/evidence_atlas/doctor.py`, `_state_entries`; `src/evidence_atlas/uninstall.py`, `_valid_run` and the runs loop of `_plan_state`.
- **Trigger:** a folder under `runs/` with mode 000, for example one left root-owned by `sudo eatlas capture`.
- **Observed:** `doctor --json` and `uninstall --json` both exit 5 with no result, and print `{"code": "PATH_UNAVAILABLE", "message": "[Errno 13] Permission denied: …"}`. `doctor --fix` repairs nothing else.
- **Expected:** doctor reports a full result with one `PATH_UNAVAILABLE` check for that entry, and uninstall keeps the entry with a reason.
- **Fix:** catch `OSError` per entry in `_state_entries`, and treat it as "keep, unreadable" in `_valid_run` and `_plan_state`.

## CLI and MCP server

### C2: the MCP validator rejects whole-number floats

- **Where:** `src/evidence_atlas/mcp_server.py`, `_is_type` for `integer`, and `_same` for `enum` and `const`.
- **Observed:** `eatlas_read {"run": …, "max_tokens": 2000.0}` returns `INVALID_ARGUMENTS 'max_tokens must be an integer, not number'`, and `depth: 1.0` is refused the same way. JSON Schema 2020-12 treats both as integers, and the advertised `inputSchema` accepts them.
- **Fix:** accept a finite float whose `is_integer()` is true and convert it to `int`; compare numbers by value in `_same`, still excluding booleans.

### C5: `prompts/get` accepts falsy non-object arguments

- **Where:** `mcp_server.py`, `arguments = params.get("arguments") or {}`.
- **Observed:** `arguments` of `[]`, `false`, `0` and `""` get a result. A non-empty string or list correctly gets `-32602`.
- **Fix:** `{} if arguments is None else arguments`, then type-check.

### C6: CLI JSON output fails on lone surrogates

- **Where:** `src/evidence_atlas/cli.py`, `_write_json` through `pack.json_bytes`. File capture takes the title from `path.name`.
- **Trigger:** `eatlas cite RUN $'rose \xff' --json`.
- **Observed:** exit 2, `INVALID_INPUT`, `'utf-8' codec can't encode character '\udcff' … surrogates not allowed`. MCP `eatlas_cite` with the same text returns `not_found`, because `mcp_server._encode` falls back to ASCII escapes. Capturing a file whose name is not valid UTF-8 (possible on Linux) fails the same way.
- **Fix:** in `_write_json`, retry with `ensure_ascii=True` on `UnicodeEncodeError`, and decode capture titles with `errors="replace"`.

## CI and tooling

### C3: Windows CI steps ignore failing commands that are not last

- **Where:** `.github/workflows/ci.yml`, the multi-line `run:` steps of the `test` job ("Install locked dependency wheels", "Build and install the package wheel", "Check and test the installed package").
- **Defect:** these steps set no `shell:`, and the workflow has no `defaults.run.shell`, so Windows runners use `pwsh`. `$ErrorActionPreference = 'stop'` does not apply to a native command's exit code, and the runner checks only `$LASTEXITCODE` at the end. On the three Windows lanes, a failed `uv export`, `uv build`, or bundled-skill and module equality assert is ignored unless it is the step's last command. This is a static reading of GitHub Actions behavior, not a run.
- **Fix:** add `defaults: run: shell: bash` to the workflow, or `shell: bash` to these steps.

### C4: CI test lanes run without `-W error`

- **Where:** `ci.yml`, `uv run --no-sync pytest -q`.
- **Defect:** `AGENTS.md`, `CONTRIBUTING.md`, [docs/verification.md](../verification.md) and `release.yml` all use `-W error`. A warning that appears only on Windows, macOS, or Python 3.11 or 3.13 passes the matrix, and the release gate runs only one lane.
- **Fix:** add `-W error` to that line.

### C7: bench render-gif overwrites the committed GIF in place

- **Where:** `bench/render_gif.py`.
- **Observed:** with a save that fails partway (`ENOSPC`), a 5,006-byte `demo.gif` becomes 14 bytes. `bench/demo.py` and `bench/render.py` already write through a temporary file and `os.replace`.
- **Fix:** save to a temporary file next to the target, then `os.replace` it.

### C8: the bench install report misstates the dependency pins

- **Where:** `bench/install.py` (`UNTESTED`), copied into `bench/results/install.json` and `bench/README.md`.
- **Defect:** the report says "the wheel pins direct dependencies exactly". Since M23, every direct dependency in `pyproject.toml` is a range, for example `aiohttp>=3.14.5,<4`.
- **Fix:** correct the string, then regenerate the result file and the README block.

## Already documented

### C1: `eatlas_read` text content can split an escapable token across pages

`eatlas_read` escapes each raw page on its own, so a cut inside `www.evil` or `ops@evil` leaves both halves unescaped in the fenced text: 31 of 320 budgets tried. Plain-text `eatlas read` and `eatlas_show` are not affected, and `structuredContent` is raw by design. This is listed under the MCP known gaps in [docs/security-model.md](../security-model.md). The fix is to build the text from `render.escape_pieces`, or to page with `display=True` and fence `display_text` as `eatlas_show` does.

## Not covered

- Windows-only code paths (junctions, `msvcrt` locking, the Windows `_retire` fallback) were read, not run. `run.ps1` under Windows PowerShell 5.1 may mangle embedded quotes in arguments; this was not verified, because no PowerShell was available.
- The stage and resume logic in `crawl.py` was read but not raced.
- Real network fetches, real agent hosts and GitHub's own Markdown renderer were not used. GFM behavior was checked with markdown-it's table rule.
- Areas the reviewers checked and found no defect include:
  - the `netguard.py` address and IDNA policy;
  - fetch redirects, deadlines and the circuit breaker;
  - decode precedence;
  - paging, tested with 60 randomized packs across raw, escaped and display modes;
  - Markdown and DOCX escaping;
  - pack, storage, setup and uninstall atomicity and ownership;
  - the release tools;
  - MCP output-schema conformance, JSON-RPC id handling, path confinement and the `--dry-run` no-network guarantee;
  - workflow action pinning and permissions.
