# Recover from a failed command

- Follow the result's `next_action` when it stays within the user's authorization. Treat stderr as diagnostics.
- On `OUTPUT_EXISTS`, choose a fresh `--out` path or resume the intended saved run.
- On an environment failure, run `eatlas doctor --json`. Use `eatlas doctor --fix --json` when the user requests repairs. Report any backup or quarantine paths returned.
- For a retryable interrupted collection, prefer `eatlas collect --resume RUN --json` over creating another run. Observe the tool deadline and site retry timing.
- On robots or destination refusal, report the source outcome. Use an approved alternative. Keep the collection policy intact.
- A verification failure identifies missing anchors or quotes that differ from the cited block. Check the source before changing the report. An approximate suggestion still requires exact verification.
