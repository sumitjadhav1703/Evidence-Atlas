# Architecture

This page describes how the `eatlas` CLI is built: its components, what each module in `src/evidence_atlas/` is responsible for, and the invariants the code keeps. It covers the code on `main` as of this page. Step-by-step pipeline walkthroughs are in [data-flow.md](data-flow.md). Repository workflow, commands and rules are in [the contributor rules](dev/contributor-rules.md) and [CONTRIBUTING.md](../CONTRIBUTING.md) and are not repeated here.

## Purpose and scope

Evidence Atlas captures sources into evidence packs whose text is split into anchored blocks (`[S1#B2]`), and verifies that a Markdown report's anchors exist and that each double-quoted phrase next to an anchor appears in the cited block. Everything runs locally. Only URL capture and `collect` use the network.

In scope here: the Python package `evidence_atlas`, the JSON schemas in `schemas/`, the plugin files at the repository root (`skills/` and the manifests), and the repository tools in `tools/` where they enforce an invariant. Out of scope: benchmarks (`bench/`) and release procedure ([docs/dev/RELEASE.md](dev/RELEASE.md)).

## Components

| Component | Where | What it is |
| --- | --- | --- |
| CLI | `src/evidence_atlas/cli.py` | A Click group, `main`, installed as the `eatlas` console script (`[project.scripts]` in `pyproject.toml`). Subcommands: `capture`, `collect`, `pack`, `read`, `show`, `check`, `cite`, `export`, `setup`, `doctor`, `uninstall`. |
| Capture and parsing | `capture.py`, `decode.py`, `html_capture.py`, `models.py`, `anchors.py` | Turn bytes into a validated `Source` with sequential blocks. |
| Collection | `crawl.py`, `frontier.py`, `fetch.py`, `http_body.py`, `robots.py`, `netguard.py`, `collection_state.py` | Bounded, robots-aware, checkpointed fetching of approved seeds and relevant links. |
| Packs and rendering | `pack.py`, `render.py`, `paging.py`, `docx_export.py`, `storage.py` | Write, reopen, page and export packs with atomic, contained writes. |
| Verification | `check.py`, `anchors.py` | Report citation and quote checks. |
| Profile management | `setup.py`, `doctor.py`, `uninstall.py`, `errors.py` | Install the bundled skills into agent folders, inspect and repair local state, remove what setup created. |
| Schemas | `schemas/evidence.schema.json`, `schemas/manifest.schema.json`, `schemas/seeds.schema.json` | JSON Schemas for `evidence.json`, `MANIFEST.json` and the `--seeds` file. The wheel ships them as `evidence_atlas/schemas` (`[tool.hatch.build.targets.wheel.force-include]`). `tests/test_m2_collect.py` and `tests/test_m8_selfheal.py` validate packs against them. |
| Skills and plugin | `skills/`, `plugin.json`, `.claude-plugin/`, `.codex-plugin/`, `.antigravity-plugin/`, `gemini-extension.json` | The `evidence-atlas` and `eatlas-research` skills, two launcher scripts (`scripts/run.sh`, `scripts/run.ps1`) four plugin manifests and a Gemini extension manifest. The wheel ships the skills as `evidence_atlas/_bundled_skill`. |

### Architecture diagram

Each arrow points from a caller to the module it calls. CLI subcommands import their modules lazily inside the command function.

The diagram shows the main call paths, not every import; the module table below lists each module's dependencies.

```mermaid
flowchart LR
    main["cli.py: main (eatlas)"]

    subgraph cmds["CLI subcommands"]
        capture_cmd["capture"]
        collect_cmd["collect"]
        readshow_cmd["read / show"]
        check_cmd["check / cite"]
        export_cmd["export / pack"]
        setup_cmd["setup"]
        doctor_cmd["doctor"]
        uninstall_cmd["uninstall"]
        mcp_cmd["mcp"]
    end

    main --> capture_cmd & collect_cmd & readshow_cmd & check_cmd & export_cmd & setup_cmd & doctor_cmd & uninstall_cmd & mcp_cmd

    mcp_py["mcp_server.py: Server, serve, call_tool (stdio JSON-RPC)"]

    subgraph capture_layer["Capture"]
        capture_py["capture.py: capture_source"]
        decode_py["decode.py: decode"]
        html_py["html_capture.py: extract_html"]
    end

    subgraph collect_layer["Collection"]
        crawl_py["crawl.py: collect, Crawl"]
        frontier_py["frontier.py: SeedScope, relevance"]
        fetch_py["fetch.py: Fetcher"]
        body_py["http_body.py: read_payload"]
        robots_py["robots.py: parse_robots"]
        netguard_py["netguard.py: guard_url, GuardedResolver, guarded_socket"]
        state_py["collection_state.py: initialize, locked"]
    end

    subgraph pack_layer["Packs"]
        pack_py["pack.py: create, load, rebuild"]
        render_py["render.py: escape_markdown, manifest_record"]
        paging_py["paging.py: read_page"]
        docx_py["docx_export.py: evidence_docx"]
        storage_py["storage.py: atomic_write, directory_path"]
    end

    subgraph verify_layer["Verification"]
        check_py["check.py: verify_report, find_anchors"]
        anchors_py["anchors.py: normalize_text, CITATION"]
    end

    subgraph profile_layer["Profile"]
        setup_py["setup.py: setup_profile, Profile"]
        doctor_py["doctor.py: diagnose"]
        uninstall_py["uninstall.py: plan_uninstall, apply_uninstall"]
    end

    models_py["models.py: Evidence, Source, Block"]

    capture_cmd -->|"file or stdin"| capture_py
    capture_cmd -->|"URL"| crawl_py
    capture_cmd --> pack_py
    collect_cmd --> crawl_py
    readshow_cmd --> paging_py
    check_cmd --> check_py
    check_cmd --> pack_py
    export_cmd --> pack_py
    export_cmd --> render_py
    export_cmd --> docx_py
    setup_cmd --> setup_py
    doctor_cmd --> doctor_py
    uninstall_cmd --> uninstall_py
    mcp_cmd --> mcp_py
    mcp_py -->|"cli helpers"| capture_py
    mcp_py -->|"cli helpers"| crawl_py
    mcp_py --> paging_py
    mcp_py --> check_py
    mcp_py --> pack_py
    mcp_py --> doctor_py
    mcp_py --> storage_py

    capture_py --> decode_py
    capture_py --> html_py
    capture_py --> models_py
    crawl_py --> capture_py
    crawl_py --> frontier_py
    crawl_py --> fetch_py
    crawl_py --> state_py
    crawl_py --> pack_py
    fetch_py --> body_py
    fetch_py --> robots_py
    fetch_py --> netguard_py
    frontier_py --> netguard_py
    paging_py --> pack_py
    paging_py --> render_py
    pack_py --> render_py
    pack_py --> storage_py
    state_py --> storage_py
    check_py --> anchors_py
    models_py --> anchors_py
    setup_py --> storage_py
    doctor_py --> setup_py
    doctor_py --> pack_py
    uninstall_py --> setup_py
```

## Modules

"Depends on" lists the internal modules and third-party packages each module imports, read from its import statements. "Boundaries" lists what the module does not do, as observed in the code.

| Module | Responsibility | Key public names | Depends on | Boundaries |
| --- | --- | --- | --- | --- |
| `__init__.py` | Marks the package. Holds only a docstring. | none | nothing | No code, no version constant. The version comes from installed metadata (`importlib.metadata.version("evidence-atlas")` in `pack.py`, `setup.py`, `doctor.py`). |
| `__main__.py` | Runs the CLI as `python -m evidence_atlas`. Used by the setup demo (`setup._demo`) and by `tools/determinism_manifest.py`. | none (calls `cli.main`) | `cli` | No logic of its own. |
| `_demo.txt` | Package data: one synthetic sentence that `setup._demo` captures and checks offline after `eatlas setup`. It ships in the wheel because the wheel includes the whole `src/evidence_atlas` folder. | none | none | Not read by any command except the setup demo. |
| `anchors.py` | Anchor syntax and the one text normalization used for hashing, matching and injection scanning. | `SOURCE_ID`, `BLOCK_ID`, `CITATION`, `anchor`, `normalize_text`, `text_sha256`, `injection_text` | stdlib only | No I/O. Keeps bidirectional controls in `normalize_text` (comment above `_INVISIBLE`). |
| `capture.py` | Turns bounded bytes into a `Source`: decodes, splits text into paragraphs or calls the HTML extractor, sets `outcome`, hashes, injection flag. Reads `EATLAS_FIXED_CLOCK` in `captured_at`. | `capture_source`, `captured_at`, `PARSER_VERSION` (`"3"`), `CAP_DIAGNOSTICS` | `anchors`, `decode`, `models`, `html_capture` (imported lazily for HTML) | No network and no file writes. It receives bytes and returns a model. |
| `check.py` | Verifies a report: masks literal Markdown, finds quotes and anchors, links them, and matches normalized quotes against normalized blocks. Optional bounded fuzzy suggestions. | `verify_report`, `find_anchors` | `anchors`, `models`, `markdown_it` | Reads no files itself (the CLI loads the pack and report). A fuzzy suggestion never changes a status. |
| `cli.py` | Parses arguments, maps errors to exit codes and JSON, and prints results. | `main` and the subcommand functions | `click`; lazy imports of every command's module | Holds no capture, crawl or check logic. Every command runs through `_Main` and `_Command`, and `_report` turns each failure into one `Problem.envelope` JSON object on stderr in machine mode. Exit codes: 1 interrupted or internal error, 2 usage and invalid input, 3 or 6 from `crawl.exit_status`, 4 from `check` and `cite`, 5 environment. |
| `collection_state.py` | The private staging folder of a collection: its name, exclusive creation, lock file and cleanup. | `stage_path`, `initialize`, `locked`, `clean_stage` | `pack` (`json_bytes`), `storage` | Does not interpret checkpoints; `crawl.py` owns their content. |
| `crawl.py` | Runs a collection (and URL capture) as checkpointed waves, then publishes the pack. Owns the depth presets, the alias table, link dispositions and the exit status. | `Seed`, `Settings`, `Checkpoint`, `Observation`, `Crawl`, `collect`, `preset_urls`, `exit_status` | `anchors`, `capture`, `collection_state`, `decode`, `fetch`, `frontier`, `models`, `netguard`, `pack`, `storage`, `pydantic`, `yarl` | Makes no HTTP requests itself; every request goes through `Fetcher.fetch`. Writes only inside its stage and through `pack.create`. |
| `decode.py` | Picks a charset (BOM, then HTTP, then a `<meta>` `charset` attribute or `http-equiv="content-type"` pragma within the first 4,096 bytes, then UTF-8, then cp1252 for HTML) from the WHATWG label table, decodes, and folds CR and CRLF to LF. | `decode`, `Format` | `models` | Refuses labels outside the WHATWG table (for example `utf-7`), with an `unknown_charset` diagnostic that names the label only when it is short and plain (`_ECHO_LABEL`). |
| `doctor.py` | Inspects and, with `--fix`, repairs only Evidence Atlas state in the profile: folders, config, installed skills, runs, cache, stale temporaries, staging folders, the install manifest. | `diagnose`, `cli_location` | `collection_state`, `errors`, `models`, `pack`, `setup`, `storage`, `uninstall`; `crawl` lazily for `Checkpoint` | Reports `NETWORK` as `not_checked`: it makes no network or DNS probes. Never follows links (`UNSAFE_PATH`). Saves files it would replace in `quarantine/` first (`_heal_run`). |
| `docx_export.py` | Builds a Word document from evidence, with tables where the grid is small enough and labeled cells otherwise. Rewrites ZIP member timestamps so output does not depend on the clock. | `evidence_docx` | `anchors`, `models`, `python-docx` | Writes no file; the CLI writes the bytes with `atomic_write`. |
| `errors.py` | Structured problems with `code`, `message`, `retryable`, `next_action` and optional `details`, and the mapping of `OSError` to codes. | `Problem` (`as_dict`, `envelope`), `InputProblem`, `filesystem_problem` | stdlib only | No I/O. |
| `fetch.py` | Guarded, robots-aware HTTP transport for one run: global and per-origin concurrency, one run deadline, manual redirects, body limits, up to three attempts per hop with jittered backoff, and a per-origin circuit breaker. | `Fetcher`, `FetchLimits`, `FetchResult`, `Request`, `USER_AGENT` | `http_body`, `models`, `netguard`, `robots`, `aiohttp`, `multidict`, `yarl` | Does not parse pages or write files. Sends no cookies (`DummyCookieJar`), ignores proxy settings (`trust_env=False`, `proxy=None`). |
| `frontier.py` | URL canonicalization, crawl scope, unsuitable-page filters and link relevance scoring. | `canonical`, `target_url`, `SeedScope`, `origin_key`, `unsuitable_page`, `topic_terms`, `relevance`, `MIN_RELEVANCE` (0.65) | `models`, `netguard`, `tld`, `yarl` | Uses only the public suffix list bundled with `tld`; `_OfflineSuffixParser.update_tld_names` raises instead of downloading. |
| `html_capture.py` | Selects primary HTML content and emits blocks in DOM order: headings, paragraphs, list items, table cells, code and quotes, with inline marks and links. Writes `<sup>`/`<sub>` text with the Unicode script forms `anchors.normalize_text` keeps distinct. Drops hidden and boilerplate content and records diagnostics. | `extract_html` | `anchors`, `models`, `lxml`, `trafilatura` | Parses with `no_network=True`. Uses `trafilatura` only to choose a content root, and only for documents up to 1,500,000 characters (`_TRAFILATURA_MAX_BYTES`). |
| `http_body.py` | Reads a response body with separate wire and decoded byte bounds for identity, gzip and deflate, including concatenated gzip members and a raw-deflate retry. | `read_payload`, `ENCODINGS`, `READ_CHUNK` | stdlib `zlib` | No network calls of its own; it consumes a stream it is given. |
| `mcp_server.py` | The opt-in MCP server behind `eatlas mcp`: newline-delimited JSON-RPC 2.0 over stdio (`initialize` handshake, protocol versions 2024-11-05 to 2025-11-25), nine tools with strict input and output schemas, paired prompts, and `eatlas://` resources for packs in the profile's runs folder. | `run_stdio`, `serve`, `Server`, `call_tool`, `validate`, `tool_prompt`, `TOOLS`, `PROMPTS`, `PROTOCOL_VERSIONS`, `MAX_MESSAGE_BYTES` (8 MiB), `RUN_ID` | `cli` (its capture, collect, report, export and error helpers); lazily `check`, `crawl`, `doctor`, `errors`, `pack`, `paging`, `render`, `setup`, `storage`, `pydantic` | Standard library only. Imported only by `eatlas mcp` and `eatlas schema cli`, so other commands do not load it. Holds no capture, crawl or check logic: each tool calls the same code as the CLI command. Writes only JSON-RPC messages to the protocol stream and points fd 1 at stderr while it runs. Resolves run IDs under `Profile.runs` and other paths only inside `Profile.home`, without following links. Writes no host configuration. |
| `models.py` | Schema version 1 Pydantic models for evidence, with strict validation (`extra="forbid"`, `strict=True`). | `Evidence`, `Source`, `Block`, `Limits`, `Diagnostic`, `CapturedLink`, `InlineMark`, `TableSpan`, `Record`, `Outcome`, `MAX_BYTES`, `MAX_SOURCES` | `anchors`, `pydantic` | No I/O. Rejects out-of-order block IDs, parents that do not precede children, duplicate source IDs and dangling `reached_from`. |
| `netguard.py` | Network destination policy: URL checks, a resolver that drops ineligible addresses, and a socket factory that checks the chosen address before the socket exists. | `guard_url`, `PolicyBlocked`, `GuardedResolver`, `guarded_socket`, `create_guarded_connector` | `aiohappyeyeballs`, `aiohttp`, `yarl` | Never dials anything itself. See [ADR 0001](adr/0001-http-stack.md). |
| `pack.py` | Builds packs in a temporary folder and moves them into place, reopens them with a size cap, and rebuilds rendered files from `evidence.json`. | `create`, `load`, `rebuild`, `derived_files`, `stale_sources`, `json_bytes`, `evidence_cap`, `EvidenceTooLarge` | `models`, `render`, `storage` | `load` refuses an `evidence.json` larger than `MAX_EVIDENCE_BYTES` without reading it. |
| `paging.py` | Pages evidence blocks under a byte budget with opaque cursors tied to the pack bytes and the selector. | `read_page`, `MAX_TOKENS` (4000) | `anchors`, `errors`, `pack`, `render`, `storage` | Read-only. Keeps a bounded in-process cache of validated packs (8 packs, 128 MiB), keyed by path and stat. |
| `render.py` | Renders `INDEX.md`, `evidence.md`, `sources/S<n>.md`, `MANIFEST.json` content and `REPORT_TEMPLATE.md`, escaping all source text. | `escape_markdown`, `escape_pieces`, `escape_boundary`, `fence_untrusted`, `evidence_warnings`, `source_markdown`, `evidence_markdown`, `index_markdown` (untrusted notice first), `manifest_record`, `REPORT_TEMPLATE` | `anchors`, `models` | Returns strings and dicts; writes nothing. |
| `robots.py` | Parses robots.txt for the `EvidenceAtlas` product token, falling back to `*` groups, with longest-match rule priority. | `parse_robots`, `RobotsRules`, `PRODUCT_TOKEN`, `ROBOTS_LIMIT` (500 KiB), `ROBOTS_PATH` | `yarl` | No network; `fetch.py` fetches the file. |
| `setup.py` | Installs the two bundled skills into agent folders, tracks ownership in an install manifest, takes the install lock, and runs an offline demo. | `setup_profile`, `Profile`, `bundle_files`, `detect_agents`, `install_lock`, `read_manifest`, `save_manifest`, `ensure_private`, `uv_problem` | `errors`, `models`, `pack`, `storage`, `platformdirs`, `pydantic`; `uninstall` lazily | Writes only under the user's home (`in_home`). When `uv` is missing, `uv_problem` returns the install command as `next_action` text; it never runs it. |
| `storage.py` | Path containment (no links, junctions or hard links in run paths) and atomic writes with file and folder fsync. | `atomic_write`, `directory_path`, `file_exists`, `is_link`, `replace_path`, `OutputExists`, `UnsafePath` | stdlib only | Follows a link only when it belongs to the operating system layout (`_resolve`, `_layout_link`, `_trusted_link`). |
| `uninstall.py` | Plans and applies removal of what setup created, all or nothing for files, keeping edited or unknown files and, without `--purge`, saved runs, backups and quarantine. | `plan_uninstall`, `apply_uninstall`, `Plan`, `NEXT_STEPS`, `staging_folders`, `read_staging_index` | `errors`, `setup`, `storage`; `doctor._validate_run` lazily | Planning has no side effects. Never removes a folder that still holds files. |

Only `fetch.py` and `netguard.py` import `aiohttp`. Only `html_capture.py` imports `lxml` and `trafilatura`.

## Core invariants

### Determinism

The same input bytes, options, parser version and clock give byte-identical packs.

- Clock: `capture.captured_at` returns `EATLAS_FIXED_CLOCK` when set (it must include a time zone) and the UTC wall clock otherwise. Both `Source.fetched_at` and `Evidence.created_at` come from it, in `cli.capture` and in `crawl.py`.
- Anchors: block IDs are assigned `B1`, `B2`, ... in output order, and `Source.validate_block_order` in `models.py` rejects any other sequence. Collected sources get `S<n>` in wave reservation order in `Crawl.observe`, not in network completion order (comment in `_process_waves`). See [ADR 0002](adr/0002-deterministic-anchors-and-verification.md).
- Serialization: `pack.json_bytes` writes UTF-8 JSON with `indent=2` and a trailing LF. `docx_export.evidence_docx` rewrites ZIP entries without wall-clock timestamps.
- Enforcement: `tools/determinism_manifest.py` captures every fixture in `tests/fixtures/m1` plus three stdin cases with `EATLAS_FIXED_CLOCK=2025-05-11T12:30:00Z` from a folder whose name has spaces and non-ASCII letters, and hashes every pack file. In CI, each of the 16 OS and Python lanes uploads its manifest and `tools/determinism_compare.py lanes --expect 16` requires them to match (`.github/workflows/ci.yml`, job `determinism-compare`).
- Tests: `tests/test_m4_determinism.py`, for example `test_a_second_run_in_another_directory_has_identical_bytes`, `test_pack_bytes_are_utf8_lf_without_bom` and `test_pack_bytes_do_not_embed_the_working_directory`.

Run folder names made without `--out` (`run-<12 hex>`, `cli._capture_destination`) and the collection ID in `run.json` are random. They are not part of the compared pack files.

### Zero-bloat core

- Runtime dependencies are the twelve packages in `[project] dependencies` in `pyproject.toml`: `aiohappyeyeballs`, `aiohttp`, `click`, `lxml`, `markdown-it-py`, `multidict`, `platformdirs`, `pydantic`, `python-docx`, `tld`, `trafilatura`, `yarl`. Development, audit, benchmark and release tools are in `[dependency-groups]` and never ship in the wheel.
- No machine-learning, headless-browser or model-provider package is a dependency, and nothing executes page JavaScript. `models.Outcome` declares a `render_required` value, but no code on `main` sets it.
- Enforcement: `tests/test_distribution_metadata.py::test_runtime_dependencies_are_exactly_the_direct_imports` requires the declared list to equal the third-party imports found in `src/evidence_atlas/`, and `::test_runtime_dependencies_are_next_breaking_ranges_not_pins` checks the version ranges against `uv.lock`. No test bans a package category by name, so adding an ML or browser package would be caught only as a new direct import that must also be declared, and by review.

### Zero active plugin hooks

The plugin folder ships skills only. No manifest declares hooks, MCP servers, commands, agents or LSP servers, and no file of those kinds exists in the plugin folder.

- Enforcement: `tests/test_agent_plugins.py::test_every_manifest_agrees_and_adds_no_active_components` checks every manifest in `MANIFESTS` against `ACTIVE_KEYS` (`hooks`, `mcpServers`, `commands`, `agents`, `lspServers`) and checks that none of `ACTIVE_FILES` exists at the repository root, which is the plugin folder.
- Launchers: `tools/skill_scan.py` applies `LAUNCHER_NETWORK` (`_launcher_findings`) to files under a skill's `scripts/` folder, so a launcher that names `curl`, `wget`, an `http(s)://` URL or a network library fails the scan.
- See [ADR 0004](adr/0004-zero-active-plugin-hooks.md).

### Network policy

Every request, redirect hop and robots.txt request goes through the same checks. [ADR 0001](adr/0001-http-stack.md) records the transport choice.

- `netguard.guard_url`: HTTPS only unless `--allow-http`; no credentials in the URL; no `localhost` names or scoped hosts; numeric hosts must be public unicast; at most 8,192 characters.
- `netguard.GuardedResolver.resolve` drops ineligible DNS answers and raises `PolicyBlocked` when none remain. `netguard.guarded_socket` checks the address actually chosen for the dial before allocating the socket. `create_guarded_connector` disables the DNS cache and connection reuse.
- `fetch.Fetcher.__aenter__` sets `trust_env=False`, a `DummyCookieJar` and `auto_decompress=False`. `Fetcher._exchange` passes `allow_redirects=False` and `proxy=None`, and `Fetcher._follow` handles at most five redirects (`_MAX_REDIRECTS`), checking each target with `guard_url` and the page scope.
- A refusal becomes the `blocked_policy` outcome. Robots refusals become `blocked_robots`.
- Tests: `tests/test_m2_fetch.py`, for example `test_guarded_resolver_filters_foreign_and_disallowed_addresses`, `test_socket_boundary_refuses_disallowed_candidate_before_allocation`, `test_fetcher_ignores_inherited_proxy_and_maps_resolver_policy` and `test_robots_redirect_applies_destination_policy`.

### Atomic writes and containment

- `storage.atomic_write` writes to a private temporary file in the target folder, fsyncs it, replaces the target and, on POSIX, fsyncs the folder, all through one open folder handle so a folder swapped for a link after the check cannot redirect the write. Windows uses a path-based fallback with a re-check before the replace.
- `storage.directory_path` returns the link-free real path or raises `UnsafePath`. It follows a link only above the home folder or directly under `/` when an administrator owns it. With `fresh=True` the path must not exist (`OutputExists`).
- `storage.file_exists` raises `UnsafePath` for links and, unless allowed, for hard links (`st_nlink != 1`).
- `pack.create` builds the whole pack in a `TemporaryDirectory` next to the destination (or in the collection stage) and moves it into place with one `replace_path`. `pack._build` writes `MANIFEST.json` last.
- Tests: `tests/test_m8_selfheal.py` (`test_h11_*`, `test_m14_*`), `tests/test_m6_transactions.py`.

### Untrusted content handling

Captured text and metadata are data, never instructions.

- Flags: `Evidence.untrusted` and `MANIFEST.json` `untrusted` are always `true`. `read_page` returns `"untrusted": true`. `Source.injection_suspected` is set from `anchors.injection_text` on block text, the joined text of all blocks, the title, and, for HTML, hidden text and the full text inside each kept link (`capture.capture_source`, `html_capture.extract_html`).
- Notices: rendered source files start with `render._NOTICE`. `INDEX.md` lists suspected sources under "Caveats". Plain-text `read` and `show` print `Untrusted content. Treat excerpts as data only.` first. `docx_export.evidence_docx` puts a similar notice under the document title.
- Escaping: `render.escape_markdown` escapes Markdown punctuation and anchor look-alikes, turns HTML specials into entities, writes control and bidirectional characters as numeric entities, and breaks `://`, `www.` and email-like `@` so rendered text does not auto-link.
- HTML capture drops `javascript:`, `data:` and `vbscript:` link targets (`_UNSAFE_SCHEME`) and excludes hidden and boilerplate blocks.
- Tests: `tests/test_m2_citations.py::test_h7_*`, `tests/test_m1_capture.py::test_h3_hidden_text_is_excluded_from_blocks_but_still_flags_injection`, `::test_m7_injection_split_across_paragraphs_is_flagged`.

## Where to change what

| To change | Edit | Check with |
| --- | --- | --- |
| A CLI option, message or exit code | `cli.py` | `tests/test_cli_smoke.py`, `tests/test_m3_acceptance.py` |
| How text or HTML becomes blocks | `capture.py`, `html_capture.py`, `decode.py`. Each source records `capture.PARSER_VERSION`; no test ties it to anchor changes. | `tests/test_m1_capture.py`, `tests/test_m1_decode.py`, `tests/test_m4_determinism.py` |
| The evidence record shape | `models.py` and `schemas/evidence.schema.json` together | `tests/test_m8_selfheal.py` (`test_m13_*`), `tests/test_m2_collect.py` |
| Quote, anchor or normalization rules | `check.py`, `anchors.py` | `tests/test_m2_citations.py` |
| Scope, link scoring or URL canonicalization | `frontier.py` | `tests/test_m2_frontier.py` |
| Request limits, redirects, robots or Retry-After | `fetch.py`, `robots.py`, `http_body.py` | `tests/test_m2_fetch.py` |
| Destination policy | `netguard.py`, after reading [ADR 0001](adr/0001-http-stack.md) | `tests/test_m2_fetch.py` |
| Waves, checkpoints or resume | `crawl.py`, `collection_state.py` | `tests/test_m2_resume.py`, `tests/test_m2_collect.py` |
| Rendered pack files or escaping | `render.py`, `pack.py` | `tests/test_m1_capture.py`, `tests/test_m4_determinism.py` |
| Paging | `paging.py` | `tests/test_m1_capture.py`, `tests/test_m3_acceptance.py` |
| Agent folders, setup, doctor or uninstall | `setup.py` (`_AGENT_ROOTS`), `doctor.py`, `uninstall.py` | `tests/test_setup_agents.py`, `tests/test_m6_transactions.py`, `tests/test_m8_selfheal.py`, `tests/test_uninstall.py` |
| Skills, launchers or plugin manifests | `skills/` and the root manifests | `tests/test_agent_plugins.py`, `tests/test_m5_launchers.py`, `python3 tools/skill_scan.py --format text` |

## Planned (not implemented)

These items are tracked in [docs/plan.md](plan.md), which also plans the module layering in [Phase A](plan.md#phase-a-critical-a-codebase-that-stays-easy-to-maintain). None of them exists in the code on `main`.

- Asynchronous MCP runs (`eatlas_job_status`) and registration of `eatlas mcp` by `eatlas setup` (Waves 6 and 7). `eatlas mcp` itself is described in the module table, [data-flow.md](data-flow.md#5-eatlas-mcp) and [ADR 0003](adr/0003-stdlib-mcp-server.md).
- A streaming, sharded pack with an `index.sqlite` anchor index, which would lift the 40-source and depth-2 limits (Wave 6.2).
- An iterative HTML5 block engine with media and semantic tags (Wave 6.1).
