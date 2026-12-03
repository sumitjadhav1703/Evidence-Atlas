# Changelog

All notable changes to Evidence Atlas are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). The owner may change the release date before tagging.

## [Unreleased]

### Added

- `eatlas mcp`: a zero-dependency MCP STDIO server (stdlib JSON-RPC 2.0). It offers nine tools with strict input and output schemas, a paired prompt per tool plus two workflow prompts, `eatlas_get_tool_prompt` for clients that don't surface prompts, a dry-run preview for `eatlas_collect`, and `eatlas://` resources for saved runs. Nothing is registered automatically; see `docs/cli-and-mcp.md` for opt-in registration.
- `eatlas schema cli` now has an `mcp` entry with the protocol versions and tool names.
- `eatlas version [--json]` reports name, version, schema version and parser version.
- `eatlas schema evidence|manifest|seeds|cli` prints a bundled schema, or a generated spec of CLI commands, options, exit codes and error codes.
- `eatlas collect --dry-run` validates seeds and settings and prints the resolved plan, with no network access or writes.
- `eatlas check -` reads the report from stdin.
- `capture --json` and `collect --json` add `injection_suspected`, `caps_applied` and `warnings`.

### Fixed

- **`check`, audit B1:** a backtick inside an autolink, HTML tag, link destination or another table cell no longer hides a visible quote. Inline literals now come from markdown-it's own parse (CommonMark with GFM tables).
- **`check`, audit B2:** a `<!--` that renders as text no longer masks the report up to a later `-->`. Only comments markdown-it parses as HTML are masked, and comments, processing instructions, CDATA sections and declarations end where browsers end them (`-->` or `--!>`, or the first `>`).
- **`check`, audit B3:** quotation marks written as character references (`&quot;`, `&#34;`, `&ldquo;`), fullwidth `＂`, guillemets `«…»` and `‹…›` in either direction, corner brackets `「…」` and `『…』`, `❝…❞`, Swedish `”…”` and backslash-escaped `\"…\"` before an anchor are checked as quotes. A closing mark before an anchor with no opening mark fails the check.
- **`check` and `cite`, audit B4:** a quote must match at word boundaries, so `"safe for adults."` no longer verifies against "unsafe for adults.". Every occurrence in the block is tried. Scripts written without spaces between words (Chinese, Japanese, Thai and others) are exempt.
- **Normalization, audit B5:** superscripts and subscripts map to `^x` and `_x` before NFKC, so `10²` no longer equals `102`. Block hashes change for text that contains them.
- **`check`, audit B6:** a verbatim quote wrapped across `> ` block-quote lines or list indentation verifies.
- **`export`:** piped or redirected `export --to md|json` writes the content instead of JSON metadata. With `--json` it returns `{path, kind, bytes}`.
- **`capture`:** file and stdin capture exit 3 on `empty` and `size_capped`, like URL capture. URL `capture --max-bytes` is limited to 5,000,000, the real fetch limit, and a larger value gives a clear usage error.
- **Error messages:** validation errors list their fields. An empty exception message no longer crashes the CLI or `doctor`.
- **Smaller fixes:**
  - `collect --out` pointing at an existing file reports `OUTPUT_EXISTS`.
  - `eatlas pack` keeps an edited `REPORT_TEMPLATE.md`.
  - MANIFEST warnings include `style_scan_capped`.
  - `schemas/seeds.schema.json` accepts `http(s)://` in any case and has the model's length limits.
- `eatlas check` no longer treats an unclosed `<!--` as a comment that hides the rest of the report. Before, a fabricated quote anywhere after it was skipped and the report could pass.
- `eatlas setup` is now all or nothing. It writes skill files first and saves the install manifest last. If any step fails, it puts every file back, removes the files and folders it created, and leaves the manifest unchanged. It never overwrites a file someone else changed in the meantime.
- `eatlas setup --dry-run` now reports what `eatlas setup` would do, so an edited skill gives the same `SKILL_CONFLICT`. Add `--yes` to preview the backup-and-replace path. `eatlas setup --uninstall` lists every removed file and folder, not only skill files, and `eatlas uninstall` no longer reports a folder as both removed and kept.
- `doctor --fix` rebuilds a damaged install manifest from installed files that match the bundle, prunes unknown entries (keeping a backup in quarantine) and repairs version skew, so `uninstall` no longer gets stuck. A run whose `evidence.json` is valid but whose `MANIFEST.json`, `INDEX.md`, `evidence.md` or `sources/*.md` drifted is rebuilt instead of quarantined. An edited `REPORT_TEMPLATE.md` is kept. A future `MANIFEST.json` schema is reported as `SCHEMA_VERSION_MISMATCH` and left alone. An `evidence.json` larger than any pack Evidence Atlas can write is refused unopened and reported as `EVIDENCE_TOO_LARGE`, never quarantined.
- `pack` names raw bytes after the source id, prunes rendered files for sources that are gone and writes `MANIFEST.json` last. Packs with an invalid heading level, a table cell without a table, an unknown `reached_from` or a timestamp without a time zone are rejected, and the evidence schema mirrors these rules. Plain `eatlas doctor` takes no collection locks, and `doctor --fix` removes stale `.eatlas-*` temporaries that no running command owns. `EROFS` maps to `READ_ONLY_FILESYSTEM`.
- A quote stays linked to its anchor across trivial punctuation: `"quote". [S1#B1]`, `"quote", [S1#B1]` and `"quote" ([S1#B1])` now verify.
- An unexpected error while capturing one page no longer aborts the collection. The page is recorded as `network_error`, or `blocked_policy` for a policy refusal, with a `capture_exception` diagnostic, and the other pages continue. Running out of memory, a full disk, cancellation and Ctrl-C still stop the run.
- `collect --resume` heals damaged staging. The checkpoint keeps the previous valid generation in `run.json.bak` and restores `run.json` from it. A saved page that is empty, truncated or not a JSON object is deleted and fetched again, and every valid saved page is reused. A well-formed page that fails the schema still stops the resume. The stage is retired under its lock when the run is published, so a concurrent `--resume` cannot publish it again. A stage abandoned before its first checkpoint is replaced by a new `collect`. A relative redirect with an encoded colon reuses an already-collected page instead of creating a duplicate source.
- `„…“` and `„…”` quotes are checked, and nested curly quotes no longer end at the inner quote. The quote that opens first in reading order wins, so quote marks inside it cannot open or close other quotes. `\„` is a literal low quote, like `\“`.
- An unclosed curly (`“`) or low (`„`) quote now fails as an unanchored quote, instead of being read as prose with its text unchecked. A quote never crosses a blank line or a code block, so a quotation that spans paragraphs, opening `“` on each and closing `”` only on the last, now fails. Quote each paragraph separately. To write a literal mark in prose, escape it as `\“` or `\„`. A lone straight quote, such as an inch mark, is still prose.
- A robots.txt `User-agent` line for another crawler whose token has a version or other suffix (`GPTBot/1.0`, `MJ12bot`, `360Spider`) now starts a new group. Before, that crawler's rules were applied to Evidence Atlas. A token is matched by its leading run of letters, `_` and `-`, so `User-agent: EvidenceAtlas/1.0` now names this crawler. A `*` counts as the wildcard only on its own, so `*bot` names no crawler.
- `--scope seeds-only` no longer follows a seed's redirect to another host on the same registrable domain. Only the seed origins, and the HTTPS upgrade of an HTTP seed, are admitted.
- Release tooling: the install smoke check and CI read the version and skill file count from the wheel, so a version bump no longer breaks them. `check_artifacts` handles a `.` sdist entry, reports duplicate wheel entries, and writes `SHA256SUMS` atomically only on PASS. `install_smoke`, `audit_report` (PEP 508 markers, non-UTF-8 files), `check_release_lock`, `determinism_manifest`, `determinism_compare` and `probe_uv_tool` fail cleanly instead of crashing. The skill scanner no longer flags the word "eval" in plain prose.
- A robots.txt larger than 500 KiB is applied from its first 500 KiB, without the line cut at the limit, as RFC 9309 asks. Before, the whole origin was deferred. CR, LF and CRLF line endings are all handled. A robots.txt client error other than 401, 403 or 429 (for example 400, 402 or 418) now places no restriction, as for 404.
- HTML capture: `<blockquote><p>` stays a quote and `<li><p>` stays a list item, keeping nested-list parent links. Inline boilerplate such as `<span class="ad">` no longer splits a paragraph. Comments between table rows are ignored, and an oversized `rowspan` is clamped.
- Undeclared UTF-8 HTML decodes as UTF-8 instead of cp1252, and `<meta charset>` is found within the first 4 KiB. A declared charset is authoritative: invalid bytes under it are replaced and reported as `decode_replacement`. Charset labels follow the WHATWG Encoding Standard table, so for example `gb2312` decodes as gb18030 and `latin1` as windows-1252.
- Links resolve against `<base href>` when it is visible and http(s), and against the requested URL when the final URL is unknown. Raw RFC 1951 `deflate` bodies and the `x-gzip`/`x-deflate` aliases decode, including a header split across chunks. A body-less (`<frameset>`) or unparseable page falls back to fragment parsing and then to a tag-stripped plain-text fallback, instead of returning nothing.
- Benchmarks: research pack tokens no longer count the report written for `eatlas check`. Pack tokens are now 20,936, 47,824 and 75,724 for quick, standard and deep. A failing `check` is reported before its output is parsed. Docs sidebar links in the benchmark corpus are labeled as boilerplate on every page, and a new test checks that every chrome string is labeled. The scorer ignores empty needles, scopes table ids to their source and counts extra tables. The README table shows failed and skipped install steps, and the README renderer refuses misplaced result markers. The install profile isolates `APPDATA` and `LOCALAPPDATA` and passes through only an allowlist of host variables. The demo recorder times out stalled steps and redacts temporary paths. Quality captures run in parallel with unchanged output, and benchmark files are written atomically.
- Tests cover every decoding branch and limit in `http_body.py`. The seeded citation test fails on any misclassified error, and the CHANGELOG pin check reads only the current sections.
- `eatlas read` and `eatlas show` cache validated packs within a process: up to 8 packs and 128 MiB, keyed by path and file stat. A pack read within 2 s of its last change, and every cached pack on Windows, has its bytes hashed again on each hit. Page fitting is linear. On a 40-source pack, walking every page in one process went from 11.6 s to 0.4 s. A single CLI call is about 13% faster. Raw pages are byte-identical to before.
- Simple-table previews order cells by row and column.
- Collect retries HTTP 429, 500, 502, 503 and 504 and temporary connection errors, up to three attempts per hop. Waits use jittered exponential backoff, honor a longer `Retry-After`, and never run past the deadline. An origin with three consecutive temporary failures is paused for 15 s, then gets one probe request. While paused, its pages are `deferred` at once and other origins keep the shared request slots. A temporary robots.txt failure defers its origin for 10 s instead of the whole run. Cached 429 and 5xx replies are no longer reused, and a reused redirect no longer waits out its `Retry-After` again.
- `check --fuzzy` searches whole blocks and tries windows one word shorter or longer. Work is budgeted per quote and per report in characters compared, so every mismatched quote can get a suggestion while the worst case stays faster than before.
- `export --to docx` lists the requested and final URLs, the fetch time and the prompt-injection warning for each source, and keeps inline formatting. A table that can't be merged falls back to labeled cells, and a missing style falls back to Normal.
- `verify_report` counts line numbers correctly for CR-only and CRLF line endings. It now reads every line ending as LF, so a multi-line `quote` in its result contains `\n` where the input had `\r\n`. `eatlas check` output is unchanged.
- CI (bug hunt C3): every `run:` step defaults to `bash`, so on Windows a failing command in a multi-line step fails the step even when it is not the last command. Before, `pwsh` checked only the last exit code.
- CI (bug hunt C4): the 12 OS and Python test lanes run `pytest -q -W error`, like the release gate, so a warning seen only on one OS or Python fails CI.
- Benchmarks (bug hunt C7): `bench/render_gif.py` saves the GIF to a temporary file next to the target and replaces it, so a failed save keeps the old `demo.gif`.
- Benchmarks (bug hunt C8): the install report no longer says the wheel pins direct dependencies exactly. They are version ranges; the locked, hash-pinned set is `requirements-release.txt`.
- A robots.txt rule that is rejected, such as `Disallow: my-files/` with no leading slash, still ends its group, so the next `User-agent` group (for example `GPTBot` with `Disallow: /`) no longer applies to Evidence Atlas. A space in a rule path is accepted, as RFC 9309 allows, and matches the `%20` in a request path (bug hunt A4).
- `--scope same-origin` admits the redirect of an HTTP seed on port 80 to its own HTTPS URL on port 443, as `seeds-only` already did. A redirect to another origin is still blocked. In both modes an HTTP seed on another port, such as 8080, no longer admits HTTPS on port 443 (bug hunt A7).
- A gzip- or deflate-labeled response with an empty body is `empty` instead of `network_error`, and an empty gzip robots.txt places no restriction instead of deferring the origin. NUL padding after a gzip member is ignored. Other trailing bytes, corrupt streams and the byte limits still fail as before (bug hunt A9).
- **MCP (bug hunt C2):** the argument validator accepts a whole-number float such as `max_tokens: 2000.0` or `depth: 1.0` as an integer, as JSON Schema 2020-12 does, and passes it to the tool as an int. `2.5`, booleans, NaN and infinity are still refused, and `enum`/`const` never match `true` to `1`. A non-finite number such as `fuzzy: NaN` is now `INVALID_ARGUMENTS`, and so is CLI `--fuzzy nan`.
- **MCP (bug hunt C5):** `prompts/get` returns `-32602` for `arguments` of `[]`, `false`, `0` or `""`, like any other non-object. A missing or `null` `arguments` is still treated as `{}`.
- **CLI (bug hunt C6):** `--json` output no longer fails with `INVALID_INPUT` when a value holds a lone surrogate, for example `eatlas cite RUN $'rose \xff' --json`; it falls back to ASCII escapes and gives the same `not_found` result as MCP. A captured file whose name is not valid UTF-8 gets U+FFFD in its title instead of failing.
- **Profile (bug hunt B7):** one unreadable folder under `runs/` (mode 000, for example left root-owned by `sudo`) no longer makes `doctor` and `uninstall` stop with exit 5 and no result. `doctor` reports a `PATH_UNAVAILABLE` check for that entry and checks the rest; `uninstall` keeps it with the reason `cannot be read; left in place`, and keeps whole any run with a folder inside it cannot list. An unreadable `runs/` folder itself is handled the same way.

### Security

- Upgraded the transitive `lxml-html-clean` from 0.4.6 to 0.4.7 for CVE-2026-141555 (GHSA-vfhw-gfwp-vxfj). The release is inside the 14-day `exclude-newer` cooldown, so `pyproject.toml` allows it with a per-package `exclude-newer-package` override, to be removed once 0.4.7 is older than 14 days.
- MCP run IDs resolve only inside the profile runs folder. Explicit paths must be absolute and inside the home folder. Resource addresses must match exact patterns, so `..`, percent-encoding and symlinks are refused. Every result with captured content carries `_meta.untrusted` and `injection_suspected`, and page text is fenced. Messages are capped at 8 MiB.
- Skills pre-approve only offline `eatlas` commands in `allowed-tools`. Collect, capture to a URL, export, setup, doctor, uninstall, file writes and the launchers still require approval.
- `run.sh` now checks `uv tool dir --bin` exit status before using its output (L9). `run.ps1` trims the bin path and uses only `eatlas.exe` on Windows (L8).
- `references/errors.md` lists every CLI error code, matched to `eatlas schema cli` by a test, and `UV_MISSING` guidance now points to the uv install page instead of running the installer.
- **`eatlas check`:** caps reports at 5 MiB and refuses symlinked reports.
- **`INDEX.md`:** starts with the untrusted-content notice.
- **Plain-text `read` and `show`:** excerpts sit between `<<<BEGIN UNTRUSTED EVIDENCE DATA>>>` and `<<<END UNTRUSTED EVIDENCE DATA>>>` fences. Fence markers that appear inside captured text are neutralized.
- **`read` and `show` JSON:** report `injection_suspected` and `suspected_sources`.
- `eatlas uninstall` always takes the install lock and checks every file before changing anything. It then moves files into a private `.eatlas-uninstall-<uuid>` folder on the same volume, puts them all back on any error, and deletes them only after the manifest is saved. An edited skill, a new hard link or a symlink found during uninstall now removes nothing. Each folder is checked again for links, junctions and reparse points just before it is removed.
- Root-owned operating-system links at or above the home folder, or directly under `/`, are followed: for example `/home -> /mnt/home`, macOS `/tmp` and `/var`, and a relocated Windows profile. Any link at or below a run, state or skill folder is refused, whoever owns it. Doctor never follows or moves links or junctions. On POSIX, `atomic_write` writes and renames through one open folder handle and fsyncs the folder. Uninstall staging folders carry an `index.json` of original paths, and `doctor` and `uninstall` report leftover staging folders.
- Text normalization drops invisible characters that do not change the sequence of characters a reader sees: soft hyphens, zero-width spaces and joiners, word joiners, byte-order marks and Unicode tag characters. They can no longer break a verbatim quote. Bidirectional controls are kept, because they reorder visible text, so a quote that differs from its source only by them still fails.
- The skill scanner catches more ways to download and run code:
  - commands split with `\` or a PowerShell backtick;
  - `| sudo -u root sh`, quoted or parenthesized shells, and `| eval sh`;
  - `$(…)`, backtick and `<(…)` substitutions;
  - shortened `-EncodedCommand` and `base64 -di`;
  - downloaders called by path or as `.exe`;
  - interpreter flags, `sudo -u`, `tee` and `eval` as a wrapper;
  - `eval` with shell syntax anywhere in Markdown.

  It also requires every package in `pip`/`uv`/`uvx`/`npx`/`npm` commands to have an exact version, applies the launcher check to directly scanned scripts, and rejects `&#60;` and `&#62;` in skill descriptions.
- The release workflow builds from hash-locked build dependencies without build isolation, checks lint, format and the installed skill bundle, and verifies `SHA256SUMS` before attestation and publishing.
- Collection also refuses the deprecated 6to4 relay anycast range `192.88.99.0/24`. A guarded connector built without a resolver now closes the resolver it created.
- Hidden HTML text is excluded from evidence packs and counted in `excluded_hidden`, while `hidden_text` and `injection_suspected` are still reported. This covers hidden blocks, table parts, links and link text. Hiding is detected through the `hidden` attribute, `aria-hidden`, `display:none`, `visibility:hidden` or `collapse`, `content-visibility:hidden`, zero opacity or font size, a transparent color, off-screen offsets, `clip`, `clip-path`, `transform:scale(0)` and simple `<style>` class and id rules. `!important` is resolved as a browser would. A later invalid `display`, `visibility`, `content-visibility`, `opacity`, `font-size` or offset value does not un-hide text. Style-rule scanning is linear and capped at 256 KiB, reported as `style_scan_capped`.
- `javascript:`, `data:` and `vbscript:` link targets are dropped, including obfuscated forms. Injection phrases split across two blocks are flagged. `utf-7`, `punycode`, `x-user-defined` and WHATWG replacement labels are refused as charsets.
- Paged `show` and human-mode `read` escape each block once and never split an anchor look-alike across pages. URLs and emails are defanged before a page is cut, so the pages of a block join to exactly one escape of it. An escaped cursor inside an anchor look-alike is refused. An escaped page too small for a whole anchor fails with `Token budget is too small for one evidence entry` instead of showing half an anchor. `escape_markdown` escapes U+2028 and U+2029.
- Injection detection ignores all format characters, including bidirectional controls. It also decodes text hidden in Unicode tag characters and flags chat-template role markers (`<|im_start|>` and similar), tool-call tags, and requests to reveal the system prompt. The flag is a warning (`injection_suspected`) and can fire on documentation that discusses these markers.
- The skill scanner reports `curl … |& bash`, a download piped into a `{ …; }` or `( … )` group that runs a shell or interpreter, and `ScriptBlock]::Create` or `$ExecutionContext.InvokeCommand.NewScriptBlock`/`InvokeScript` of a PowerShell download as download-and-execute (bug hunt A5).
- The skill scanner's launcher check also reports `/dev/tcp/`, `/dev/udp/`, `nc`, `ncat`, `TcpClient` and `HttpClient` (bug hunt A6).
- The skill scanner accepts PNG, JPEG and GIF files whose first bytes match the format signature, instead of failing them as `invalid_utf8`. Other content under those extensions fails as `binary_mismatch`, and image names under a skill's `scripts/` folder get no allowance (bug hunt A10).
- **HTML capture, A1:** text inside `noframes`, `noembed`, `datalist` and `rp`, and the fallback content of `video` and `audio`, is hidden text. Browsers never render it, so it is excluded and reported (`hidden_text`, `injection_suspected`) instead of becoming citable blocks. A page with "Your browser does not support video" fallback text is now flagged.
- **HTML capture, A2:** more CSS hiding forms exclude and flag their text like `display:none`. They are the `/` alpha syntax (`rgb(0 0 0 / 0)`), `hsl()`, `hsla()` and `hwb()` with zero alpha, `#0000` and `#rrggbb00`, a negative alpha or opacity, a zero-area `clip: rect()`, `clip-path: inset()` of 50% or more, the `scale` property, a zero x or y factor in `scale()` or `scale3d()`, and `translate*()` shifts of -1000 or more, including the `-webkit-` and `-ms-` aliases.
- **HTML capture, A3:** link anchor text skips `script`, `style`, `template`, `svg` and other discarded elements. Their text no longer steers `collect` relevance or reaches `why`, `links.json` or `INDEX.md`. An injection phrase anywhere inside a kept link flags the page, even when element boundaries split it from the visible text.
- **HTML capture, A8:** `font-size:0` and `visibility:hidden` are inherited. A descendant that resets them shows its text again, so the common `font-size:0` whitespace hack no longer drops visible text and flags the page. A relative size (`em`, `%`) of a zero size stays hidden, and the hidden parent's own text is still excluded and flagged. A negative `font-size` is now an invalid declaration that cannot replace an earlier one.

### Changed

- `eatlas-research` gains the launcher fallback, a `collect --dry-run` preview step, `cite`, `--fuzzy`, `check -` and the full exit-code table 0–6.
- All plugin manifests carry the same publisher metadata and version. The Antigravity manifest adds three suggested prompts. `skills/evidence-atlas/agents/openai.yaml` is new.
- **Breaking for machine callers:**
  - **Error output:** whenever output is machine-readable (`--json`, or stdout is not a terminal), every failure on every command is one `{code, message, retryable, next_action, details}` JSON object on stderr. New codes include `INVALID_ARGUMENTS`, `INVALID_INPUT`, `INVALID_CURSOR`, `UNKNOWN_SOURCE`, `UNKNOWN_BLOCK`, `TOKEN_BUDGET_TOO_SMALL`, `REPORT_TOO_LARGE`, `INTERRUPTED` and `INTERNAL_ERROR`.
  - **`show --json`:** `text` is now the raw block text, so copied quotes pass `eatlas check`. The escaped form is in `display_text`.
- **Existing packs:** `INDEX.md` bytes changed because the untrusted notice moved to the top. `eatlas doctor` reports existing packs as `RUN_DERIVED_DRIFT` until `eatlas pack` or `eatlas doctor --fix` rebuilds them.
- Performance improvements with byte-identical output. A 500 KB HTML capture takes 0.095 s in process instead of 0.181 s, and 0.264 s through the CLI instead of 0.357 s. Verifying 50 quotes against 24,000 blocks takes 4 ms instead of 74 ms, and fuzzy suggestions are about 3× faster. A robots.txt check against 20,000 literal rules takes 1.2 µs per URL instead of 559 µs. DOCX export uses a single-pass ZIP writer. Private crawl observation files are written as compact JSON, and existing indented staging files still resume.
- Runtime dependencies are declared as ranges from the locked version up to the next major version (next minor for 0.x). Exact versions and hashes stay in `uv.lock` and `requirements-release.txt`.
- CI cancels superseded pull request runs, caches uv keyed on `uv.lock`, runs ruff once in a separate `lint` job, and retries the dependency audit only when it was unavailable. Dependabot groups minor and patch updates.
- `parser_version` is now `"3"` (`capture.PARSER_VERSION`), because the HTML capture fixes A1, A2, A3 and A8 change which blocks and links some pages produce. Recapture a page to get the new blocks; existing packs keep their recorded version. The B5 superscript and subscript mapping in `normalize_text` also changes block hashes for blocks that contain those characters.

## [0.1.0] - 2026-11-29

### Added

- `eatlas` CLI with `capture`, `collect`, `pack`, `read`, `show`, `cite`, `check`, `export`, `setup` and `doctor`, and `python -m evidence_atlas` as a fallback entry point.
- Offline capture of HTML, plain text and standard input into an evidence pack: `MANIFEST.json`, `INDEX.md`, one `sources/S<n>.md` per source, `evidence.json`, `links.json`, `REPORT_TEMPLATE.md`, plus Markdown and DOCX exports. Anchors take the form `S<n>#B<m>` and are stable for the same input and parser version.
- Guarded collection of approved public URLs with depth presets (`quick`, `standard`, `deep`), a relevance-ordered frontier, robots.txt checks, connect-time destination policy, byte limits, per-origin pacing and `--resume`.
- `eatlas check` verifies that each cited anchor exists and each adjacent quote appears in the cited block, with optional approximate suggestions.
- Two agent skills, `evidence-atlas` and the explicit-only `eatlas-research`, with plugin manifests for Claude Code, Codex and the portable Agent Plugins format (including Kiro's `author` and `keywords` fields).
- `eatlas setup` installs the bundled skills for Claude Code, Codex, Cursor, Gemini CLI, Copilot CLI, OpenCode, Kiro and Cline, and into the shared `~/.agents/skills` folder, with tracked ownership and backups. `eatlas doctor` diagnoses and repairs owned state.
- Native plugin packages around the same skills folder: an Antigravity CLI manifest (`.antigravity-plugin/plugin.json`) and a Cursor catalog (`.cursor-plugin/marketplace.json`). GitHub Copilot CLI, Factory Droid, Kiro and Devin Desktop install the existing plugin files. No plugin runs hooks, starts servers or downloads the CLI.
- `eatlas uninstall` previews what it would remove, `--yes` removes only unedited files that setup created plus the program's settings and cache, and `--purge --yes` also removes saved evidence packs, backups and quarantined data. Every kept path is listed with its reason. `eatlas setup --uninstall` remains as an alias for `eatlas uninstall --yes`.
- `docs/agents.md` gives install, update and remove steps for 13 agent harnesses, and says where no plugin is possible and why.
- Benchmarks in `bench/` with committed results: extraction quality on 44 synthetic pages, the seeded citation-error test, startup, capture and collection performance, a synthetic research-flow measurement, and clean-profile install timing.

### Security

- Collection is HTTPS by default and validates every destination, redirect and robots.txt request at connect time against private, loopback, link-local, CGNAT, multicast and metadata addresses.
- Captured text is marked untrusted, anchor look-alikes are escaped, injection-style phrases are flagged and exports are inert.
- Release gates in CI: a drift check between `uv.lock` and the hash-pinned `requirements-release.txt`, a `pip-audit` audit of the runtime pins with dated exceptions, a static skill scanner, and a byte comparison of fixed-clock packs across Windows, Linux and macOS on Python 3.11 to 3.13.
- Pillow is no longer a project dependency, which resolves 43 development-only Dependabot alerts. The demo GIF renderer, `bench/render_gif.py`, declares `pillow==13.0.0` inline and runs with `uv run --script`.
- pytest is updated to 9.0.3 for GHSA-6w46-j5rx-g56g.
- Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

### Changed

- The repository is now `sumitjadhav1703/Evidence-Atlas`. Package metadata, plugin manifests and documentation use the new name.

### Fixed

- Windows packs no longer carry a spurious `parse_recovery` diagnostic for valid HTML5 pages. The lxml Windows wheel bundles libxml2 2.11, which reports elements such as `main` and `article` as unknown tags.

### Known limitations

- Authenticated research sessions in Claude Code and Codex, a Kiro Power import and PowerShell launcher execution outside CI are untested. Cursor, Gemini CLI, Copilot CLI and OpenCode follow their documented skill folders but have not been run with these skills.
- PDF input, keyless discovery, JavaScript rendering and an MCP server are not part of this release.
- `uv tool install` resolves transitive dependencies at install time and is not hash-verified. The hash-verified route installs `requirements-release.txt` with `--require-hashes` before the wheel.
- The skill scanner is a static line checker. A clean scan does not prove a skill is safe. Its documented gaps are listed in `docs/evidence/M4.md`.
- Benchmark numbers come from synthetic pages on one macOS arm64 machine.
