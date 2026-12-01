# Recover from a failed command
With `--json`, a failed command writes one JSON object to stderr with `code`, `message`, `retryable`, `next_action` and `details` (null or an object such as `{"param": "--out"}`).

- Follow the result's `next_action` when it stays within the user's authorization. Treat stderr as diagnostics.
- On `OUTPUT_EXISTS`, choose a fresh `--out` path or resume the intended saved run.
- On `INVALID_ARGUMENTS` or `INVALID_INPUT`, fix the option named in `details` or the fields listed in `details.errors`.
- On `INVALID_CURSOR`, rerun the same command without `--cursor`. On `TOKEN_BUDGET_TOO_SMALL`, rerun with the `--max-tokens` value in `details.minimum` or more.
- On an environment failure, run `eatlas doctor --json`. Use `eatlas doctor --fix --json` when the user requests repairs. Report any backup or quarantine paths returned.
- For a retryable interrupted collection, prefer `eatlas collect --resume RUN --json` over creating another run. Observe the tool deadline and site retry timing.
- On robots or destination refusal, report the source outcome. Use an approved alternative. Keep the collection policy intact.
- A verification failure identifies missing anchors or quotes that differ from the cited block. Check the source before changing the report. An approximate suggestion still requires exact verification.
