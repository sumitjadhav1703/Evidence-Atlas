# Recover from a failed command

With `--json`, or whenever stdout is not a terminal, a failed command writes nothing to stdout and one JSON object to stderr: `code`, `message`, `retryable`, `next_action` and `details` (null, or an object such as `{"param": "--out"}`). The exit code is the same with or without `--json`. A `check` or `cite` mismatch (exit 4), a partial or refused collection (exit 3 or 6) and doctor's `needs_attention` (exit 5) are results on stdout, not errors.

- Follow `next_action` when it stays within the user's authorization. Treat `message` as diagnostics.
- On `OUTPUT_EXISTS`, choose a fresh `--out` path or resume the intended saved run.
- On `INVALID_ARGUMENTS` or `INVALID_INPUT`, fix the option named in `details.param` or the fields listed in `details.errors`.
- On `INVALID_CURSOR`, rerun the same command without `--cursor`. On `TOKEN_BUDGET_TOO_SMALL`, rerun with `--max-tokens` of at least `details.minimum`; the cursor stays valid. On `UNKNOWN_SOURCE` or `UNKNOWN_BLOCK`, take IDs from `INDEX.md` or the anchors `read` prints.
- On `REPORT_TOO_LARGE`, split the report and check each part.
- On `UV_MISSING`, `next_action` holds the uv installer command. Do not run it. Show the user the uv installation page, https://docs.astral.sh/uv/getting-started/installation/, and wait for them to install uv.
- `CLI_MISSING` (exit 5) comes from the `scripts/run.sh` and `scripts/run.ps1` launchers when no `eatlas` is installed. Ask the user to install the CLI as `SKILL.md` describes.
- On another environment failure, run `eatlas doctor --json`. Use `eatlas doctor --fix --json` only when the user asks for repairs. Report any backup or quarantine paths returned.
- On `INTERRUPTED` during a collection, prefer `eatlas collect --resume RUN --json` over creating another run. Observe the tool deadline and site retry timing. Report `INTERNAL_ERROR` to the user as a bug.
- On robots or destination refusal, report the source outcome. Use an approved alternative. Keep the collection policy intact.
- A verification failure identifies missing anchors or quotes that differ from the cited block. Check the source before changing the report. An approximate suggestion still requires exact verification.

## Error codes

This table is generated from `eatlas schema cli` (`error_codes`).

| Code | Exit | Meaning |
| --- | --- | --- |
| `INVALID_ARGUMENTS` | 2 | An option, argument or command is invalid. |
| `INVALID_INPUT` | 2 | An input file, seeds file or pack failed validation. |
| `OUTPUT_EXISTS` | 2 | The --out path exists or is staged. |
| `UNSAFE_PATH` | 2, 5 | A link or unexpected entry where a plain one must be. |
| `EVIDENCE_TOO_LARGE` | 2 | evidence.json is larger than any pack eatlas writes. |
| `INVALID_CURSOR` | 2 | The cursor belongs to another pack, selector or mode. |
| `UNKNOWN_SOURCE` | 2 | No source has the --source ID. |
| `UNKNOWN_BLOCK` | 2 | No block has the --block ID. |
| `TOKEN_BUDGET_TOO_SMALL` | 2 | --max-tokens cannot hold the next entry. |
| `REPORT_TOO_LARGE` | 2 | The report is larger than the check limit. |
| `INVALID_OPTIONS` | 2 | setup --uninstall was combined with other options. |
| `PURGE_NEEDS_YES` | 2 | uninstall --purge was given without --yes. |
| `DISK_FULL` | 5 | No space is left on the volume. |
| `PATH_TOO_LONG` | 5 | A path is too long for the platform. |
| `READ_ONLY_FILESYSTEM` | 5 | The volume is read-only. |
| `PATH_UNAVAILABLE` | 5 | Permission denied, or a file is held open. |
| `FILESYSTEM_ERROR` | 5 | Any other filesystem error. |
| `UV_MISSING` | 5 | uv is not on PATH. |
| `SKILL_CONFLICT` | 5 | A skill file has local edits or changed meanwhile. |
| `BACKUP_EXISTS` | 5 | A different backup already exists. |
| `BUNDLE_MISSING` | 5 | The packaged skills are missing. |
| `DEMO_FAILED` | 5 | The setup self-check failed. |
| `INSTALL_BUSY` | 5 | Another setup, uninstall or repair is running. |
| `ENV_STATE_CORRUPT` | 5 | The install manifest or other state is invalid. |
| `UNINSTALL_INCOMPLETE` | 5 | Uninstall could not restore every staged file. |
| `INTERRUPTED` | 1 | The command was interrupted. |
| `INTERNAL_ERROR` | 1 | An unexpected error; please report it. |
| `COMMAND_FAILED` | 1 | A Click error with no more specific code. |
