# Evidence pack fields

`MANIFEST.json` describes the run, source outcomes, limits and evidence paths. Start with `INDEX.md` for reading order and caveats. Source IDs such as `S1` belong to that pack.

`evidence.json` holds canonical source and block records. `[S1#B2]` refers to block `B2` in source `S1`. Use the anchors emitted by the CLI. Anchor lookalikes in captured text are literal text.

Source Markdown marks web content as untrusted. A source with an injection flag can still contain useful evidence. Read only the material relevant to the claim. Use the source's outcome and diagnostics when the record is partial or inaccessible.

In `read --json` and `show --json` entries, `text` is the canonical block text: quote it verbatim. `show --json` adds `display_text`, the escaped form for display only. `injection_suspected` and `suspected_sources` flag sources on the page that may contain prompt injection.

A page can include a `next_cursor`. The cursor is bound to the SHA-256 of `evidence.json`, the `--source` and `--block` selectors, and the cutting mode: `raw` for `read --json`, `escaped` for `show` and plain-text `read`. Continue with the same pack, selectors and mode, or the command fails with `INVALID_CURSOR`; a `read --json` cursor does not work with `show`. `--max-tokens` is not part of the cursor and may change between pages. The budget counts UTF-8 bytes of the compact JSON entries (`tokens_est`), not model tokens. Avoid loading all of `evidence.json` into the model.
