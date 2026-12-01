# CLI reference and machine contract

This page describes the `eatlas` command line as it is implemented on this branch: every command, option, output field, exit code and error code. It was written by hand from [`src/evidence_atlas/cli.py`](../src/evidence_atlas/cli.py) and the modules it calls, and is checked again in the final docs pass. The function names are the stable reference; line numbers drift, so this page avoids them. `eatlas schema cli` prints a generated summary of the same commands, options and codes. There is no MCP server yet. The last section lists the planned MCP work (spec task 4.2), which is not implemented.

For the on-disk files these commands read and write, see [Storage and schemas](storage-and-schemas.md). For development commands, see [CONTRIBUTING.md](../CONTRIBUTING.md).

## Overview

`eatlas` is a Click group (`main`, class `cli._Main`) with thirteen commands:

| Command | Purpose |
| --- | --- |
| [`capture`](#capture) | Capture one URL, local file or standard input into a new evidence pack. |
| [`collect`](#collect) | Collect approved seed URLs and bounded, topic-relevant links into a new pack, or preview the plan with `--dry-run`. |
| [`read`](#read) | Page through a pack's blocks with anchors, within a token budget. |
| [`show`](#show) | Like `read`, optionally narrowed to one block; JSON adds an escaped `display_text`. |
| [`check`](#check) | Verify the anchors and quoted phrases in a Markdown report, from a file or standard input. |
| [`cite`](#cite) | List every block that contains a phrase. |
| [`export`](#export) | Export canonical JSON, rendered Markdown or a Word document. |
| [`pack`](#pack) | Rebuild a pack's derived files from `evidence.json`. |
| [`setup`](#setup) | Install the bundled skills into the user's agent folders. |
| [`doctor`](#doctor) | Inspect, and with `--fix` repair, Evidence Atlas state in this profile. |
| [`uninstall`](#uninstall) | Remove what Evidence Atlas created. Previews unless `--yes`. |
| [`version`](#version) | Print the package, evidence schema and parser versions. |
| [`schema`](#schema) | Print a bundled JSON Schema or the generated CLI specification. |

Group options: `--version` prints `eatlas, version <package version>` and exits 0. `--help` works on the group and on every command. Running `eatlas` with no command prints the help and exits 2 (Click's behavior for a group without a subcommand); this is the one exit-2 case that never prints an error envelope.

On Windows, when stdout or stderr is not a terminal, the group reconfigures that stream to UTF-8 with `\n` newlines, so piped output has the same bytes on every platform.

### Machine mode

Every command has a `--json` flag ("Emit machine-readable output."). For results, machine mode is decided by `cli._as_json`:

```python
def _as_json(machine: bool) -> bool:
    return machine or not sys.stdout.isatty()
```

So results are JSON when `--json` is given **or** when stdout is not a terminal (piped, redirected, or run from a script or agent). A human sees text only when stdout is a terminal and `--json` is absent. `export` is the exception: its output depends only on `--json`, never on the terminal (audit H12; see [`export`](#export)).

JSON is written by `cli._write_json` through `pack.json_bytes`: UTF-8, `ensure_ascii=False`, two-space indentation, keys in insertion order, one trailing newline. Results go to stdout. Error envelopes go to stderr.

Machine mode also changes what `read` and `show` return:

- `read --json` returns raw block text. Plain-text `read` prints escaped text inside data fences.
- `show --json` returns the raw text in `text` and its escaped form in `display_text`. Plain-text `show` prints escaped text inside data fences.

No `--format auto|json|text` option was added. `capture --format` already selects the input parser (`html` or `text`), so a global `--format` would clash with it, and `--json` plus the terminal check already covers each output choice.

### How failures are reported

Every failure leaves through one path. `cli._Command.invoke` turns a `Problem`, `ValueError` or `OSError` raised by a command into a coded failure, and `cli._Main.main` reports it, together with Click's own usage errors, interrupts and unexpected exceptions:

- **Machine mode** (`--json` on the command line, or stdout not a terminal): one [error envelope](#error-json) on stderr and no result on stdout. `--json` counts when it appears before any `--` argument separator, so usage errors are reported as JSON even before Click has parsed the options.
- **Plain text** (a terminal without `--json`): Click-style text. Usage and input errors print `Usage: ...`, `Try 'eatlas <cmd> --help' for help.` and `Error: <message>`; coded input errors such as `UNKNOWN_SOURCE` add their next action to the message. Environment errors print `Error: <message>`, and for profile commands the `next_action` on the next line. An unexpected exception prints a Python traceback.

The exit code is the same in both modes. Results that are not errors stay on stdout and print no envelope: `check` exit 4, `cite` exit 4, `capture` and `collect` exits 3 and 6, and `doctor` exit 5 for `needs_attention`.

## Commands

Option types use Click's names. "Flag" means a boolean switch that defaults to off. Every option without a listed default is unset (`None`) unless given.

### capture

`eatlas capture [OPTIONS] [INPUT_SOURCE]` — capture a URL, a local file, or standard input (`-`) into a new pack (`cli.capture`).

| Argument or option | Type | Default | Bounds and notes |
| --- | --- | --- | --- |
| `INPUT_SOURCE` | text | none | Optional. A value starting with `http://` or `https://` (any case) is a URL; `-` is stdin; anything else must be a regular file. Required unless `--resume` is given. |
| `--format` | choice `html`, `text` | file: `html` for `.html`/`.htm`, else `text`. stdin: `text`. URL: from the response `Content-Type` (`text/html` and `application/xhtml+xml` are HTML) | Forces the parser. |
| `--out` | path | a new folder `run-<12 hex>` under the profile's `runs` folder | Must not exist. |
| `--resume` | directory path | none | Resume an interrupted URL capture. Must be used alone (with `--json` allowed). |
| `--allow-http` | flag | off | URL capture only. Using it with a file or stdin is a usage error. |
| `--high-recall` | flag | off | Keep non-primary blocks that are not boilerplate. |
| `--keep-raw` | flag | off | Store the kept input bytes under `raw/`. |
| `--max-bytes` | integer range 1–5,242,880 | file and stdin: 5,242,880 (5 MiB, `models.MAX_BYTES`). URL: 5,000,000 | Bytes kept. Input beyond it is cut and the source gets a `size_capped` diagnostic. A URL capture accepts at most 5,000,000 (`fetch.FetchLimits.max_bytes`, repeated in `crawl.Settings`); a larger value is an `INVALID_ARGUMENTS` usage error naming `--max-bytes` (audit M15). |
| `--json` | flag | off | Machine mode. |

Behavior:

- **File or stdin** is captured in-process as source `S1`. The title is the file name or `Standard input`. If more than `--max-bytes` arrive, `caps_applied` gets `max_bytes` and the outcome is `size_capped`. A pack with no text blocks has outcome `empty`.
- **URL** runs the collection engine in `capture` mode: one seed, depth 0, `max_urls` 1, scope `seeds-only`. It stages and resumes like [`collect`](#collect) and writes `run.json` and `links.json` into the pack.

Output:

| Mode | Output |
| --- | --- |
| Human | `<run path> (<outcome>)` |
| JSON | `{"run", "outcome", "source_id", "injection_suspected", "caps_applied", "warnings"}` |

| Field | Type | Meaning |
| --- | --- | --- |
| `run` | string | Absolute run path. |
| `outcome` | string | The source outcome, such as `ok`, `empty` or `size_capped`. |
| `source_id` | string | Always `S1`. |
| `injection_suspected` | boolean | The source was flagged for prompt injection (see [Security model](security-model.md#prompt-injection-in-captured-content)). |
| `caps_applied` | array of string | `limits.caps_applied` of the pack, for example `max_bytes` or `parser_limit`. |
| `warnings` | array of string | The same strings as `MANIFEST.json` `warnings`. |

Exit codes: every capture, URL or not, takes its exit code from `crawl.exit_status` (see [Exit codes](#exit-codes)): 0 if the outcome is `ok`, 6 if it is `blocked_policy` or `blocked_robots`, 3 for any other outcome, including `empty` and `size_capped` (audit M18). The pack is written and the result printed before the exit. Exit 2 for usage errors and `OUTPUT_EXISTS`. Exit 5 for filesystem errors.

Errors raised:

- `INVALID_ARGUMENTS`: `Use --resume without other capture options`, `Provide a URL, local file, stdin (-), or --resume`, `--allow-http applies to URL capture`, `Input must be a regular file: <path>`, and a URL `--max-bytes` above 5,000,000.
- `INVALID_INPUT`: `EATLAS_FIXED_CLOCK must include a timezone`, and pydantic validation errors (for example a URL longer than 8,192 characters).
- `OUTPUT_EXISTS` when `--out` already exists, or when a collection is already staged for that path.
- With no `--out`, failures creating the profile's private `data` and `runs` folders are profile errors with the filesystem codes in [Error codes](#error-codes), exit 5.

### collect

`eatlas collect [OPTIONS]` — collect approved seeds and bounded topic-relevant links (`cli.collect`).

| Option | Type | Default | Bounds and notes |
| --- | --- | --- | --- |
| `--seeds` | file path | none | A JSON array of `{"url", "why"}` objects (see [seeds schema](storage-and-schemas.md#seedsschemajson)). At most 5,000,000 bytes. Use either `--seeds` or `--url`, not both. |
| `--url` | text, repeatable | none | Approve one seed URL per use; its `why` is empty. |
| `--topic` | text | none | Required for a new collection; must not be blank. Stored stripped. Used to rank links. At most 4,000 characters. |
| `--depth` | choice `0`, `quick`, `1`, `standard`, `2`, `deep` | `standard` (1) | `quick` = 0, `standard` = 1, `deep` = 2. |
| `--max-urls` | integer range 1–40 | preset for the depth: 8, 20 or 40 | Must also fit the depth preset and admit every distinct seed. |
| `--max-bytes` | integer range 1–5,000,000 | 5,000,000 | Per-response byte limit. |
| `--scope` | choice `seeds-only`, `same-origin`, `same-domain` | `same-domain` | Which discovered links may be followed. |
| `--out` | path | none | Required for a new collection (optional with `--dry-run`). Must not exist: an existing folder or file is `OUTPUT_EXISTS` (audit L11). |
| `--resume` | directory path | none | Resume a collection that was started with `--out <path>`. Must be used alone (with `--json` allowed). |
| `--allow-http` | flag | off | Allow `http://` URLs. |
| `--high-recall` | flag | off | Keep non-primary blocks that are not boilerplate. |
| `--dry-run` | flag | off | Validate the seeds and settings and print the plan. Makes no DNS lookup or request and creates no folder. Cannot be combined with `--resume`. |
| `--json` | flag | off | Machine mode. |

Depth presets (`crawl._PRESETS`):

| Depth | Max seeds | Max URLs | Links admitted per page | Run deadline |
| --- | --- | --- | --- | --- |
| 0 (`quick`) | 8 | 8 | 0 | 60 s |
| 1 (`standard`) | 20 | 20 | 3 | 120 s |
| 2 (`deep`) | 25 | 40 | 5 | 240 s |

Other fixed bounds: at most 6 concurrent requests and 2 per origin (`fetch.FetchLimits`), a seed URL of at most 8,192 characters matching `(?i)^https?://`, a `why` of at most 4,000 characters, and a link relevance threshold of 0.65 (`frontier.MIN_RELEVANCE`). The fetcher ignores proxy environment variables (`trust_env=False`).

Output:

| Mode | Output |
| --- | --- |
| Human | `<run path> (<count> <outcome>, ...)`, outcomes sorted by name |
| JSON | `{"run", "counts", "injection_suspected", "suspected_sources", "caps_applied", "warnings"}` |

| Field | Type | Meaning |
| --- | --- | --- |
| `run` | string | Absolute run path. |
| `counts` | object | `{"<outcome>": <count>}`, keys sorted. |
| `injection_suspected` | boolean | At least one source was flagged for prompt injection. |
| `suspected_sources` | array of string | The flagged source IDs, in pack order. |
| `caps_applied` | array of string | `limits.caps_applied` of the pack, for example `max_urls`. |
| `warnings` | array of string | The same strings as `MANIFEST.json` `warnings`. |

`--dry-run` prints a plan instead (`cli._collection_plan`). It builds the same `Settings` and `crawl.Crawl` a real run builds, so the settings and seed errors of a real run are raised here too. It does not check for a staged collection or take the stage lock:

| Field | Meaning |
| --- | --- |
| `dry_run` | `true`. |
| `mode` | `collect`. |
| `out` | The resolved `--out` path, or null when it was not given. |
| `topic`, `depth`, `preset`, `scope` | The resolved settings; `preset` is `quick`, `standard` or `deep`. |
| `max_seeds`, `max_urls`, `max_bytes`, `links_per_page`, `deadline_seconds` | The resolved limits and the preset's fixed bounds. |
| `allow_http`, `high_recall` | The flags. |
| `distinct_seeds` | Seeds left after canonical de-duplication. |
| `seeds` | `[{url, why, request_url, allowed}]`. `request_url` is the canonical URL that would be requested, or null; `allowed` is false when the destination policy refuses the URL as written (for example `http://` without `--allow-http`, or a literal private address). DNS is not consulted. |

Human dry-run output: `Dry run. Would collect <n> seeds (depth <d> <preset>, scope <scope>, up to <m> URLs, <s> s).`, then one line per seed, marked `(refused by policy)` when refused.

Exit codes: from `crawl.exit_status` — 0 if every source is `ok`, 6 if every source is `blocked_policy` or `blocked_robots`, otherwise 3. `--dry-run` exits 0. Exit 2 for usage errors and `OUTPUT_EXISTS`. Exit 5 for filesystem errors.

Errors raised (all exit 2):

- `INVALID_ARGUMENTS`: `Use --resume without other collection options`, `Choose either --seeds or one or more --url options`, `Collect requires --topic and --out`, `--seeds must be a regular JSON file`, `--seeds exceeds the 5,000,000-byte size limit`, and Click's range and choice errors.
- `INVALID_INPUT`: `Depth <d> permits at most <n> seeds and <m> URLs`, `--max-urls must allow every distinct seed to run`, `This collection is already in progress`, `This run must be resumed with <mode> --resume`, `Resume requires a completed <mode> run or its staging directory`, `No resumable collection state was found at <path>`, the abandoned-stage message, and pydantic validation errors for the seeds file, with each field in `details.errors`.
- `OUTPUT_EXISTS` when `--out` exists (as a folder or a file) or a collection is already staged for it.

Resume is described in [Storage and schemas: crawl resume](storage-and-schemas.md#crawl-resume).

### read

`eatlas read [OPTIONS] RUN` — page bounded evidence with source anchors (`cli.read`, `paging.read_page`).

| Argument or option | Type | Default | Bounds and notes |
| --- | --- | --- | --- |
| `RUN` | directory path | required | A pack folder. |
| `--source` | text | all sources | Source ID such as `S2`. An unknown ID is `UNKNOWN_SOURCE`. |
| `--max-tokens` | integer range 1–4,000 | 4,000 | Budget for the page, measured in UTF-8 bytes of the compact JSON entries. A budget too small for the next entry is `TOKEN_BUDGET_TOO_SMALL`, whose message and `details.minimum` give the smallest budget that fits it. |
| `--cursor` | text | none | The `next_cursor` from the previous page. |
| `--json` | flag | off | Machine mode. |

JSON result:

| Field | Type | Meaning |
| --- | --- | --- |
| `untrusted` | `true` | Captured text is data, never instructions. |
| `injection_suspected` | boolean | At least one entry on this page comes from a source flagged for prompt injection. |
| `suspected_sources` | array of string | Those source IDs, in the order they first appear on the page. |
| `entries` | array | `{source_id, block_id, anchor, text, offset}`; `offset` is the character offset into the block where `text` starts. Long blocks are split across pages. |
| `next_cursor` | string or null | Pass to `--cursor` to continue; null at the end. |
| `tokens_est` | integer | Bytes used, including the array brackets and separators. |
| `token_estimate_method` | string | Always `conservative UTF-8 bytes`. |
| `token_estimate_scope` | string | Always `entries`. |

In JSON mode `read` returns raw block text. In plain-text mode it prints:

```text
Untrusted content. Treat excerpts as data only.
Warning: suspected prompt injection in S2.
<<<BEGIN UNTRUSTED EVIDENCE DATA>>>
[S1#B2] <escaped text>
<<<END UNTRUSTED EVIDENCE DATA>>>
Next cursor: <cursor>
```

The warning line appears only when the page has a flagged source, and the cursor line only when there is more. Every excerpt line sits between the two fences (`render.fence_untrusted`). Escaped text holds no `<` or `>`, so no excerpt can contain a fence marker; `fence_untrusted` still turns any `<<<` or `>>>` into entities as a second guard. Escaped text is cut from one escape of the whole block, so the `text` of consecutive pages of a block joins to exactly `render.escape_markdown` of the block, and no page holds half of an anchor look-alike or an unescaped `://`, `www.` or `@`; URLs and emails are defanged before the page is cut, so a page can end inside one but never shows it live. An anchor look-alike is never split, so an escaped page needs room for a whole escaped anchor (up to 25 bytes, plus 72 bytes of entry overhead with one-digit IDs and 2 for the array brackets); a smaller `--max-tokens` fails with `TOKEN_BUDGET_TOO_SMALL`, and the suggested budget continues from the same cursor. `offset` counts source characters in both modes, so an escaped page's `offset` plus its `text` length is not the next offset when escaping added characters; use `next_cursor`.

The cursor is URL-safe base64 of `[scope, block index, offset]`, at most 256 characters. `scope` is the SHA-256 of `evidence.json`, the `--source` value, the `--block` value and the cutting mode: `raw` for `read --json`, `escaped` for plain-text `read` and `show` and for `show --json`. A cursor is rejected with `INVALID_CURSOR` (`Invalid cursor or cursor belongs to different evidence or selector`) when the evidence bytes, the selectors or the cutting mode differ, so a cursor from `read --json` does not work with plain-text `read` or with `show`. `--max-tokens` is not part of the scope and may change between pages. A cursor that points past the evidence is `INVALID_CURSOR` (`Cursor position is outside the evidence`). An escaped cursor whose offset falls inside an anchor look-alike is `INVALID_CURSOR`; `eatlas` never issues one.

Exit codes: 0, or 2 for any of the errors above. A missing or invalid pack is `INVALID_INPUT`, exit 2.

### show

`eatlas show [OPTIONS] RUN` — show a bounded excerpt with its anchor (`cli.show`). It takes the same arguments and options as [`read`](#read), plus:

| Option | Type | Default | Notes |
| --- | --- | --- | --- |
| `--block` | text | all blocks | Block ID such as `B12`. An unknown ID is `UNKNOWN_BLOCK`. Combine with `--source` to select one block of one source. |

`show --json` entries are `{source_id, block_id, anchor, text, display_text, offset}`. `text` is the canonical block text, so a quote copied from it verbatim passes `eatlas check` (audit section 9.B item 3). `display_text` is the same range escaped with `render.escape_markdown`, cut from one escape of the whole block as described for `read`. Pages are cut between escape pieces, and both fields count toward `--max-tokens`, so a `show --json` page holds about half the text of a `read --json` page. Before task 4.1, `show --json` put the escaped text in `text`.

Plain-text `show` prints escaped text inside the same fences as `read`. Other fields and exit codes match `read`.

### check

`eatlas check [OPTIONS] REPORT` — verify report citations and the double-quoted phrases directly before them (`cli.check`, `check.verify_report`).

| Argument or option | Type | Default | Bounds and notes |
| --- | --- | --- | --- |
| `REPORT` | existing file path, or `-` | required | A regular Markdown file, or `-` to read the report from standard input. Read as UTF-8 (a BOM is ignored); invalid UTF-8 is `INVALID_INPUT`. At most 5,242,880 bytes (`cli._MAX_REPORT_BYTES`, the same cap for a file and stdin); a larger report is `REPORT_TOO_LARGE`. A symbolic link, junction or other non-regular entry is refused with `UNSAFE_PATH` (`storage.file_exists`), and the file is opened with `O_NOFOLLOW` where the platform has it (audit L10). Hard links are accepted. |
| `--run` | directory path | required | The pack the report cites. |
| `--fuzzy` | float range (0, 1] | off | Minimum similarity for approximate suggestions. Suggestions search whole blocks around words shared with the quote, with windows one word shorter than, equal to and one word longer than the quote. Bounds: quotes up to 160 normalized characters and 64 blocks per quote, with a character-based work budget per quote and per report (see [data flow](data-flow.md)); once the report budget is spent, later quotes get no approximate suggestion. Suggestions never change a status. |
| `--json` | flag | off | Machine mode. |

The checker finds anchors such as `[S3#B12]` and quotes in `"..."`, `“...”` or `„...“` style. A quote binds to the anchor that follows it, with only whitespace or `.,;:()`, en or em dashes, or hyphens between them. Code spans, code blocks and HTML comments are ignored. Quotes and block text are compared after Unicode NFKC normalization, removal of invisible format characters, folding of curly quotes and dashes, and whitespace collapsing (`anchors.normalize_text`).

JSON result:

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | `verified` or `not_found` | `verified` only when there is at least one check and every check is verified. |
| `counts` | object | Counts for `verified`, `not_found`, `anchor_missing`, `quote_mismatch`. |
| `checks[].status` | string | `verified`; `anchor_missing` (anchor not in the pack); `quote_mismatch` (quote not in the cited block); `not_found` (a quote with no anchor). |
| `checks[].line`, `checks[].column` | integer | 1-based position of the quote or anchor. |
| `checks[].anchor` | string or null | The cited anchor without brackets. |
| `checks[].quote` | string or null | The quoted text, with Markdown backslash escapes removed. |
| `checks[].suggested_anchor` | string or null | The first block that contains the quote exactly, for a failed check. |
| `checks[].approximate` | object or null | `{"anchor", "score"}` when `--fuzzy` found a close block and there was no exact suggestion. |

Human output prints `No citations or quotes found.` or one `<line>:<column> <status> [<anchor>]` line per check, with `Exact match in [...]` and `Approximate match in [...] (<score>)` hints.

Exit codes: 0 when `status` is `verified`; 4 otherwise, including a report with no citations or quotes. Exit 2 for usage errors or a bad pack, 5 for filesystem errors.

### cite

`eatlas cite [OPTIONS] RUN QUOTE` — find every block that contains a phrase (`cli.cite`, `check.find_anchors`).

| Argument or option | Type | Default | Notes |
| --- | --- | --- | --- |
| `RUN` | directory path | required | A pack folder. |
| `QUOTE` | text | required | Matched as a substring after the same normalization as `check`. |
| `--json` | flag | off | Machine mode. |

JSON result: `{"quote": "<as given>", "anchors": ["S1#B1", ...], "status": "verified" | "not_found"}`. Human output prints one `[anchor]` line per match, or `No exact match found.`

Exit codes: 0 when at least one block matches, 4 when none does, 2 for a bad pack, 5 for filesystem errors.

### export

`eatlas export [OPTIONS] RUN` — export canonical JSON, rendered Markdown or a Word document (`cli.export`).

| Argument or option | Type | Default | Notes |
| --- | --- | --- | --- |
| `RUN` | directory path | required | A pack folder. |
| `--to` | choice `md`, `json`, `docx` | required | Export format. |
| `--json` | flag | off | Write the export into the pack and print metadata instead of content. |

The output depends only on `--to` and `--json`, never on whether stdout is a terminal (audit H12):

| `--to` | Without `--json` | With `--json` |
| --- | --- | --- |
| `json` | Prints the bytes of `evidence.json` to stdout. Writes nothing. | Prints `{"path": "<run>/evidence.json", "kind": "json", "bytes": <size>}`. Writes nothing. |
| `md` | Prints the rendered Markdown to stdout. Writes nothing. | Writes `<run>/evidence.md` atomically and prints `{"path", "kind": "md", "bytes"}`. |
| `docx` | Writes `<run>/evidence.docx` atomically and prints its path as text. | Writes `<run>/evidence.docx` and prints `{"path", "kind": "docx", "bytes"}`. |

`bytes` is the size of the exported content. So `eatlas export RUN --to md > report.md` writes Markdown, and `eatlas export RUN --to json | jq .` reads the canonical JSON. Before task 4.1, a pipe switched `md` and `json` to the metadata output and wrote `evidence.md`.

For each source, the Word document lists its outcome, requested URL, final URL (when different), fetch time and, for a flagged source, a prompt-injection warning. Block text keeps bold, italic, code, strike, subscript and superscript marks as run formatting. Link text is underlined, and the document contains no hyperlinks or fields. A table that cannot be built as a Word grid is shown as labeled cells after the line `Table shown as labeled cells.`. A pack captured with `EATLAS_FIXED_CLOCK` exports to the same bytes every time.

Exit codes: 0, 2 for a bad pack (`INVALID_INPUT`), 5 for filesystem errors.

### pack

`eatlas pack [OPTIONS] RUN` — rebuild derived files from canonical evidence (`cli.pack`, `pack.rebuild(run, keep_template=True)`).

| Argument or option | Type | Default | Notes |
| --- | --- | --- | --- |
| `RUN` | directory path | required | A pack folder with `evidence.json`. |
| `--json` | flag | off | Machine mode. |

It rewrites `INDEX.md`, `evidence.md`, `sources/S<n>.md` and `MANIFEST.json`; writes `REPORT_TEMPLATE.md` only when it is missing, so an edited template is kept, the same rule as `doctor --fix` (before task 4.1, `pack` overwrote it); writes `links.json` as `[]` only if it is missing; and deletes `sources/S<n>.md` files for sources that are no longer in the evidence. Output: the run path (human) or `{"run": "<absolute run path>"}` (JSON). Exit codes: 0, 2 for a missing or invalid pack, 5 for filesystem errors.

### setup

`eatlas setup [OPTIONS]` — install the bundled skills into this user's agent folders (`cli.setup`, `setup.setup_profile`).

| Option | Type | Default | Notes |
| --- | --- | --- | --- |
| `--dry-run` | flag | off | Preview every change. With `--yes`, preview the backup-and-replace path. |
| `--yes` | flag | off | Back up and replace existing skill files that have local edits. |
| `--uninstall` | flag | off | Same as `eatlas uninstall --yes`. Cannot be combined with `--dry-run` or `--yes` (`INVALID_OPTIONS`, exit 2). |
| `--json` | flag | off | Machine mode. |

Skills go to the agents that are detected (their config folder exists or one of their binaries is on `PATH`), and always to Claude Code and Codex:

| Agent | Detected by folder | or binary | Skills installed under |
| --- | --- | --- | --- |
| claude | `~/.claude` | `claude` | `~/.claude/skills` |
| codex | `~/.codex` | `codex` | `~/.agents/skills` |
| cursor | `~/.cursor` | `cursor`, `cursor-agent` | `~/.cursor/skills` |
| gemini | `~/.gemini` | `gemini` | `~/.gemini/skills` |
| copilot | `~/.copilot` | `copilot` | `~/.copilot/skills` |
| opencode | `~/.config/opencode` | `opencode` | `~/.config/opencode/skills` |
| kiro | `~/.kiro` | `kiro`, `kiro-cli` | `~/.kiro/skills` |
| cline | `~/.cline` | `cline` | `~/.cline/skills` |

The two skills are `evidence-atlas` and `eatlas-research`. A real setup (not `--dry-run`) runs under the install lock, writes files before the ownership manifest, rolls back on any failure, and then runs an offline self-check: it captures the bundled `_demo.txt` and checks a one-line report against it in a scratch folder under the cache.

JSON result:

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | `ok`, `dry_run` or `uninstalled` | |
| `agents` | array | `{id, detected, path}` for all eight agents. |
| `changes` | array | `{path, action}`; `action` is `unchanged`, `mkdir`, `create`, `update`, `adopt` (identical untracked file now tracked, with `--yes`), `backup` or `initialize` (config). With `--uninstall`: `remove` or `preserve`. |
| `demo` | object or null | `{"capture": "ok", "check": "verified"}` after a real setup; null for `--dry-run` and `--uninstall`. |
| `next_action` | string | `Run eatlas doctor --json to inspect this profile.` |

With `--uninstall` the result also carries the [`uninstall`](#uninstall) fields `purge` (false), `remove`, `keep` and `next_steps`. Human output prints each change other than `unchanged` as `<action> <path>`, then `OK. Offline capture and citation check passed.` after the self-check, then `next_action`.

Errors (exit 5, JSON on stderr in machine mode): `UV_MISSING` (not raised with `--uninstall`), `SKILL_CONFLICT`, `BACKUP_EXISTS`, `BUNDLE_MISSING`, `DEMO_FAILED`, `INSTALL_BUSY`, `ENV_STATE_CORRUPT`, `UNSAFE_PATH`, the filesystem codes, and with `--uninstall` the uninstall codes. `INVALID_OPTIONS` exits 2.

### doctor

`eatlas doctor [OPTIONS]` — inspect the current profile's Evidence Atlas state (`cli.doctor`, `doctor.diagnose`).

| Option | Type | Default | Notes |
| --- | --- | --- | --- |
| `--fix` | flag | off | Repair only Evidence Atlas state in this profile. Takes the install lock. |
| `--json` | flag | off | Machine mode. |

JSON result:

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | `ok` or `needs_attention` | `needs_attention` when any check has status `problem`. |
| `checks` | array | One object per finding, below. |
| `paths` | object | `home`, `data`, `cache`, `config`, `runs`, `quarantine`, `manifest`, `config_file` as strings. |

Each check has `code`, `status`, `message`, `retryable`, `next_action` (empty string when there is nothing to do), and `path` when it concerns a path. `status` is `ok`, `problem`, `fixed`, `info` or `not_checked`. Human output prints `<status> <message>` and, when present, the `next_action` on the next line.

The check codes and what `--fix` does for each are listed in [Error codes](#error-codes) and explained in [Storage and schemas: self-healing recovery](storage-and-schemas.md#self-healing-recovery).

Exit codes: 0 when `status` is `ok` (fixed, info and not-checked items do not count as problems); 5 when it is `needs_attention`, in JSON and human mode alike. A failure that stops doctor itself (for example `INSTALL_BUSY`, `BACKUP_EXISTS`, `SKILL_CONFLICT` during repair, or an unsafe profile path) exits 5 with an error object on stderr.

### uninstall

`eatlas uninstall [OPTIONS]` — remove the files Evidence Atlas created; previews unless `--yes` (`cli.uninstall`, `uninstall.py`).

| Option | Type | Default | Notes |
| --- | --- | --- | --- |
| `--yes` | flag | off | Apply the removal. Without it, nothing changes. |
| `--purge` | flag | off | Also delete saved runs, backups and quarantine. Needs `--yes`. |
| `--json` | flag | off | Machine mode. |

The plan removes only: skill files that setup created and that still match the recorded SHA-256; `config.json`, `install-manifest.json` and `install.lock`; cache entries and setup's `demo-*` scratch folders; folders that end up empty; and with `--purge`, valid runs, quarantine entries and backups. Everything else is kept and reported with a reason. Applying moves files into a `.eatlas-uninstall-<32 hex>` staging folder first and puts them all back if any step fails.

JSON result:

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | `preview` or `uninstalled` | |
| `purge` | boolean | |
| `remove` | array | `{path, kind}`; `kind` is `skill`, `settings`, `manifest`, `lock`, `cache`, `run`, `quarantine`, `backup` or `folder`. |
| `keep` | array | `{path, reason}`; `reason` is one of `modified since setup`, `existed before setup`, `not created by Evidence Atlas`, `saved evidence; use --purge`, `backup of your edited file; use --purge`, `quarantined data; use --purge`, `not a valid evidence pack`, `symbolic or hard link; not followed`, `folder still holds files`, `uninstall staging folder; delete it by hand`, or `left by an interrupted uninstall; index.json inside lists each file's original path`. |
| `next_steps` | array | `uv tool uninstall evidence-atlas` and the Claude Code plugin removal step. |

`--purge` without `--yes` refuses and exits 2. In machine mode it writes this object to stderr:

```json
{
  "code": "PURGE_NEEDS_YES",
  "message": "--purge deletes saved evidence and backups, so it needs --yes.",
  "retryable": false,
  "next_action": "Review the list, then run eatlas uninstall --purge --yes.",
  "details": {"would_remove": [{"path": "...", "kind": "..."}]},
  "would_remove": [{"path": "...", "kind": "..."}]
}
```

Exit codes: 0 for a preview or a completed uninstall; 2 for `PURGE_NEEDS_YES`; 5 for `SKILL_CONFLICT`, `UNINSTALL_INCOMPLETE`, `INSTALL_BUSY`, `ENV_STATE_CORRUPT`, `UNSAFE_PATH` and the filesystem codes.

### version

`eatlas version [--json]` — print the package, evidence schema and parser versions (`cli.version`).

JSON result: `{"name": "evidence-atlas", "version": "<package version>", "schema_version": 1, "parser_version": "<capture.PARSER_VERSION>"}`. `schema_version` is the `schema_version` that `models.Evidence` writes. Human output: `eatlas <version> (evidence schema <n>, parser <p>)`. `eatlas --version` still prints `eatlas, version <version>`. Exit 0.

### schema

`eatlas schema [--json] NAME` — print a bundled schema or the CLI specification (`cli.schema`). `NAME` is one of:

| Name | Output |
| --- | --- |
| `evidence`, `manifest`, `seeds` | The bytes of `schemas/<name>.schema.json`. The wheel bundles them as `evidence_atlas/schemas/` (`[tool.hatch.build.targets.wheel.force-include]`); a source checkout reads the repository's `schemas/` folder. |
| `cli` | A JSON specification generated from the Click commands at run time (`cli._cli_spec`): `name`, `version`, `machine_mode`, `commands` (each with `name`, `help`, `arguments` and `options`, every parameter with its `type`, `required`, flags, default, choices and `min`/`max` bounds), `exit_codes`, `error_envelope` and `error_codes` (each with `code`, `exit_codes` and `meaning`). |

The output is JSON in every mode; `--json` is accepted for uniformity. Exit 0, or 2 for an unknown name.

## Exit codes

These are every exit code the code sets (`cli.py`, `crawl.exit_status`). `eatlas schema cli` lists the same table as `exit_codes`.

| Code | Meaning | Set by |
| --- | --- | --- |
| 0 | Success. | All commands. |
| 1 | Interrupted (`INTERRUPTED`) or an unexpected internal error (`INTERNAL_ERROR`). | `cli._Main.main`. Not part of the stable contract: an internal error is a bug to report. |
| 2 | Usage or input error. | Click usage errors (including bare `eatlas`); every `ValueError` a command raises (`INVALID_INPUT` and the coded input errors); `OUTPUT_EXISTS`; `PURGE_NEEDS_YES`; `INVALID_OPTIONS`. |
| 3 | Empty or partial result: at least one source is not `ok`, and not every source was refused by policy. | `capture` (file, stdin and URL) and `collect`, through `exit_status`. |
| 4 | Verification failed. | `check` when not every reference verified (or there are none); `cite` when nothing matched. |
| 5 | Environment problem. | Any `OSError` a command raises (the filesystem codes); every failure inside `setup`, `doctor`, `uninstall` and the default `capture` destination (`cli._profile_errors`); `doctor` reporting `needs_attention`. |
| 6 | Every source was refused by policy: all outcomes are `blocked_policy` or `blocked_robots`. | `capture` and `collect`, through `exit_status`. |

The only code that changed in task 4.1 is file and stdin `capture`, which now exits 3 instead of 0 for `empty` and `size_capped` (audit M18).

## Error JSON

In machine mode, every failure writes exactly one JSON object to stderr (`errors.Problem.envelope`, or `cli._usage_envelope` for Click usage errors):

```json
{
  "code": "INVALID_ARGUMENTS",
  "message": "Invalid value for '--max-tokens': 0 is not in the range 1<=x<=4000.",
  "retryable": false,
  "next_action": "Run eatlas read --help and correct the arguments.",
  "details": {
    "command": "eatlas read",
    "param": "--max-tokens"
  }
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `code` | string | Stable upper-case code from the table below. |
| `message` | string | What went wrong. Never empty. May contain paths and the operating-system error text. |
| `retryable` | boolean | True when retrying the same command may succeed once the condition clears. |
| `next_action` | string | What to do next. For `UV_MISSING` it is the uv installer command for the platform; agents should show it to the user, not run it. |
| `details` | object or null | Always present; null when there is nothing to add. |

`details` by code:

| Code | `details` |
| --- | --- |
| `INVALID_ARGUMENTS` | `command` (for example `eatlas read`); `param` when one parameter is at fault (`--max-tokens`, or an argument name such as `REPORT`); `possibilities` for a misspelled option. |
| `INVALID_INPUT` from pydantic | `errors`: up to 20 `{loc, msg, type}` objects, `loc` being the field path such as `[0, "url"]`; `count`: the total number of errors. The input values are never included. The message names the first field, for example `0.url: String should match pattern '(?i)^https?://'`. |
| `OUTPUT_EXISTS` | `{"param": "--out"}`. |
| `TOKEN_BUDGET_TOO_SMALL` | `max_tokens` (as given) and `minimum`, the smallest budget that fits the next entry. |
| `UNKNOWN_SOURCE`, `UNKNOWN_BLOCK` | `source` or `block`: the ID given. |
| `REPORT_TOO_LARGE` | `limit`: 5,242,880. |
| `PURGE_NEEDS_YES` | `would_remove`: `[{path, kind}]`. The same list stays at the top level as `would_remove`, as before task 4.1. |
| all others | null. |

`Problem.as_dict()` keeps its four keys and adds `details` only when there are any, because doctor checks embed it (`{**problem.as_dict(), "status", "path"}`) and keep their shape. The CLI envelope always uses `Problem.envelope()`, which always has `details`.

A ValueError whose message is empty or blank gets the message `Invalid input.` instead of failing with `IndexError` (audit M16).

## Error codes

Every code defined or used in `src/evidence_atlas/`. "Where" says whether the code arrives as a command error on stderr, as a doctor check, or both.

### Command errors

| Code | Where | Retryable | Meaning | Next action (as emitted) |
| --- | --- | --- | --- | --- |
| `INVALID_ARGUMENTS` | every command (exit 2) | no | Click rejected an option, argument or command, or a command's own argument check failed. | Run `eatlas <cmd> --help` and correct the arguments. |
| `INVALID_INPUT` | every command that reads input or a pack (exit 2) | no | A `ValueError`: a seeds file, pack or setting failed validation, a report is not UTF-8, a pack has no `evidence.json`, or a collection cannot resume. | Correct the listed fields (or the input) and retry. |
| `OUTPUT_EXISTS` | `capture`, `collect` (exit 2) | no | The `--out` path exists, or a collection is already staged for it. | Choose a new path for `--out` or use `--resume` with a saved run. |
| `UNSAFE_PATH` | run paths and `check` reports (exit 2); `setup`, `doctor`, `uninstall`, default `capture` destination (exit 5); doctor check | no | A link or unexpected entry where a plain one must be, or a platform folder outside the home folder. | Run paths: Use a path without symbolic links, junctions or hard links. Reports: Pass the report file itself, or pipe it with eatlas check -. Profile: Check the profile path and remove any unsafe links. |
| `EVIDENCE_TOO_LARGE` | commands that open a pack (exit 2); doctor check | no | `evidence.json` is larger than any pack Evidence Atlas writes. | Check where this evidence.json came from. |
| `INVALID_CURSOR` | `read`, `show` (exit 2) | no | The cursor is malformed, belongs to other evidence, selectors or cutting mode, or points outside the evidence. | Pass the `next_cursor` from the same command, pack and selectors, or start again without `--cursor`. |
| `UNKNOWN_SOURCE` | `read`, `show` (exit 2) | no | No source has the `--source` ID. | Use a source ID listed in INDEX.md or MANIFEST.json. |
| `UNKNOWN_BLOCK` | `show` (exit 2) | no | No selected block has the `--block` ID. | Use a block ID from the anchors that eatlas read prints. |
| `TOKEN_BUDGET_TOO_SMALL` | `read`, `show` (exit 2) | no | `--max-tokens` cannot hold the next entry. The message ends with `Use --max-tokens <n> or more.` | Rerun the same command with a larger --max-tokens; the cursor stays valid. |
| `REPORT_TOO_LARGE` | `check` (exit 2) | no | The report is larger than 5,242,880 bytes. | Split the report and check each part. |
| `PURGE_NEEDS_YES` | `uninstall` (exit 2) | no | `--purge` was given without `--yes`. | Review the list, then run `eatlas uninstall --purge --yes`. |
| `INVALID_OPTIONS` | `setup` (exit 2) | no | `--uninstall` combined with `--dry-run` or `--yes`. | Run `eatlas setup --uninstall` on its own, or preview with `eatlas uninstall`. |
| `INTERRUPTED` | every command (exit 1) | yes | Ctrl-C or end of input stopped the command. | Rerun the command. An interrupted collection resumes with --resume. |
| `INTERNAL_ERROR` | every command (exit 1), machine mode only | no | An unexpected exception. In plain-text mode Python prints the traceback instead. | Report this bug with the command you ran; see CONTRIBUTING.md. |
| `UV_MISSING` | `setup` (exit 5); doctor check | no | `uv` is not on `PATH`. | The uv install command for the platform. |
| `SKILL_CONFLICT` | `setup`, `uninstall`, `doctor --fix` (exit 5) | `setup` without `--yes`: no. Changed during the operation: yes | A skill file has local edits, or changed while the command ran. | The message varies by command, for example "Review the file and rerun eatlas setup --yes to back it up and update it." (`setup.py`, `uninstall.py`, `doctor.py`). |
| `BACKUP_EXISTS` | `setup --yes`, `doctor --fix` (exit 5) | no | The backup path for a skill file or `config.json` holds different bytes. | Move the conflicting backup and retry. |
| `BUNDLE_MISSING` | `setup`, `doctor`, `uninstall` (exit 5) | no | The packaged skills are missing from the installation. | Reinstall Evidence Atlas from its official wheel. |
| `DEMO_FAILED` | `setup` (exit 5) | no | The offline self-check did not capture or verify. | Run `eatlas doctor --json` to inspect the current profile. |
| `INSTALL_BUSY` | `setup`, `uninstall`, `doctor --fix` (exit 5) | yes | Another setup, uninstall or repair holds `install.lock`. | Wait for the other command to finish, then retry. |
| `ENV_STATE_CORRUPT` | `setup`, `uninstall` (exit 5); doctor check | no | `install-manifest.json` is invalid (or, in doctor, other corrupt state). | Run `eatlas doctor --fix`, then retry. |
| `UNINSTALL_INCOMPLETE` | `uninstall` (exit 5) | no | Uninstall failed and could not put every staged file back. | Move each file back to the path listed in `index.json`, then rerun `eatlas uninstall`. |
| `DISK_FULL` | every command (exit 5); doctor check | yes | `ENOSPC`, or the profile volume has no free space. | Free disk space and retry. |
| `PATH_TOO_LONG` | every command (exit 5) | no | `ENAMETOOLONG` (Windows error 206). | Use a shorter path in your profile. |
| `READ_ONLY_FILESYSTEM` | every command (exit 5) | no | `EROFS`. | The folder is on a read-only volume. Choose a writable location and retry. |
| `PATH_UNAVAILABLE` | every command (exit 5); doctor check | yes | Permission denied (`PermissionError`), or doctor cannot read and write a managed folder. | Check write permissions or close the program holding the file, then retry. |
| `FILESYSTEM_ERROR` | every command (exit 5) | no | Any other `OSError`. | Check the profile path and retry. |
| `COMMAND_FAILED` | every command | no | A Click error that is not a usage error; no current command raises one. | Run eatlas --help and correct the command. |

The filesystem codes come from `errors.filesystem_problem` and now apply to every command: an `OSError` in `capture`, `read` or `export` is reported with the same code as one in `setup`.

### Doctor checks

| Code | Statuses | Meaning | What `--fix` does |
| --- | --- | --- | --- |
| `MANAGED_DIRECTORY` | ok | A managed folder exists with mode 0700 (POSIX) or the profile ACL (Windows). | — |
| `MANAGED_DIRECTORY_MISSING` | problem, fixed | A managed folder (`data`, `cache`, `config`, `runs`, `quarantine`) is missing. | Creates it with mode 0700. |
| `MANAGED_PERMISSIONS` | problem, fixed | A managed folder's mode is not 0700. | Sets mode 0700. |
| `PATH_UNAVAILABLE` | problem | The user cannot read and write a managed folder. | Nothing. Check permissions. |
| `CONFIG` | ok | `config.json` is exactly `{"schema_version": 1}`. | — |
| `CONFIG_MISSING` | problem, fixed | No `config.json`. | Writes the default. |
| `ENV_STATE_CORRUPT` | problem, fixed | Unreadable config, invalid install manifest, unknown manifest entries, corrupt run or cache entry. | Backs up and resets the config; rebuilds or prunes the manifest; moves a corrupt run or cache entry to quarantine. |
| `SCHEMA_VERSION_MISMATCH` | problem | Config, install manifest or run uses a schema version this release does not support. | Nothing. Use the release that wrote it. |
| `INSTALLED_SKILLS` | ok | Tracked skill files match the bundle. | — |
| `SKILL_DRIFT` | problem, fixed | An installed skill file differs from the bundle. | Backs up the current bytes and restores the bundled file. |
| `SKILL_VERSION_SKEW` | problem, fixed | The manifest's `tool_version` differs from the CLI version. | Records the CLI version, if no other skill problem remains. |
| `RUN_DERIVED_DRIFT` | problem, fixed | Derived files of a run are missing, stale or left over; `evidence.json` is intact. | Saves the old copies under quarantine and runs `pack.rebuild(keep_template=True)`. |
| `EVIDENCE_TOO_LARGE` | problem | `evidence.json` is larger than any pack Evidence Atlas writes. | Nothing. The run is left in place and not read. |
| `COLLECTION_RESUMABLE` | info | A stage's `run.json` is damaged but `run.json.bak` is valid. | Nothing. Resume with `eatlas collect --resume`. |
| `COLLECTION_IN_PROGRESS` | info | A running collection holds the stage's lock (seen only with `--fix`). | Nothing. |
| `STALE_TEMP` | problem, fixed | A temporary entry older than 24 hours. | Removes it, when no live command can own it. |
| `UNINSTALL_STAGING_LEFT` | problem | An interrupted uninstall left a staging folder. | Nothing. Restore by hand from `index.json`. |
| `UNSAFE_PATH` | problem | An entry is a link or holds one. | Nothing. Doctor never follows or moves links. |
| `UV` | ok | `uv` is on `PATH`. | — |
| `UV_MISSING` | problem | `uv` is not on `PATH`. | Nothing. |
| `PYTHON` | ok | Reports the running Python version. | — |
| `CLI_PATH` | ok, info | Whether `eatlas` is on `PATH`. Off `PATH` is information only. | Nothing. |
| `NETWORK` | not_checked | Doctor runs no network or DNS probes. | — |
| `DISK_FULL` | problem | The profile volume has no free space. | Nothing. |

## Environment variables

The CLI reads one variable of its own:

| Variable | Read by | Effect |
| --- | --- | --- |
| `EATLAS_FIXED_CLOCK` | `capture.captured_at`  | Replaces the wall clock for every `created_at` and `fetched_at`. Must be an ISO 8601 date and time with a time zone; it is converted to UTC and written with a `Z` suffix. A value without a time zone fails with `EATLAS_FIXED_CLOCK must include a timezone` (exit 2 inside `capture` and `collect`). Used for reproducible packs; see [Storage and schemas: determinism](storage-and-schemas.md#fixed-clock-determinism). |

The CLI also depends on standard variables through the libraries it uses: `HOME` (and the user profile on Windows) via `Path.home()`; the platform state folders via `platformdirs`, which on Linux honors `XDG_DATA_HOME`, `XDG_CACHE_HOME` and `XDG_CONFIG_HOME` (every resolved folder must still sit inside the home folder, or the command fails with `UNSAFE_PATH`); and `PATH`, used to detect `uv`, `eatlas` and the agent binaries. HTTP proxy variables are ignored by the fetcher.

## Planned (not implemented) — spec task 4.2

Nothing in this section exists on this branch. It summarizes spec task 4.2, tracked in [docs/todo.md](todo.md#still-to-do). There is no `eatlas mcp` command and no `mcp_server.py`.

Task 4.1, the CLI machine contract described above, is implemented: the error envelope, offline capture exit statuses, raw `show --json` text, terminal-independent `export`, `eatlas version`, `eatlas schema`, `collect --dry-run`, `check -`, the URL `--max-bytes` bound and the report size cap. It did not add `--format auto|json|text` (see [Machine mode](#machine-mode)) or raise the 5,000,000-byte fetch limit, which `fetch.FetchLimits` and `crawl.Settings` own.

Task 4.2, MCP server and skill parity:

- `eatlas mcp`: a standard-library JSON-RPC 2.0 MCP server over stdio, in a new `mcp_server.py`.
- Tools: `eatlas_capture`, `eatlas_collect`, `eatlas_read`, `eatlas_show`, `eatlas_check`, `eatlas_cite`, `eatlas_export`, `eatlas_doctor`, `eatlas_job_status` and `eatlas_get_tool_prompt`, with strict input and output schemas.
- `prompts/list` and `prompts/get` with one prompt per tool, and `eatlas_get_tool_prompt` for clients without prompt support.
- Resources under `eatlas://run/{id}/*` (such as `INDEX.md`, `MANIFEST.json` and `sources/{source_id}.md`), confined to the profile's `runs` folder, and `_meta.untrusted: true` on captured content.
- Errors returned as `isError: true` with a `call_template` the caller can fix and resend, and `dry_run` preflight for large crawls (the CLI's `collect --dry-run` plan is the starting point).
- Skill updates: correct `allowed-tools`, launcher fallbacks, and every error code documented in the skill's `references/errors.md`.
