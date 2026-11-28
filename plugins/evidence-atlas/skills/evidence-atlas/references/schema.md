# Evidence pack fields

`MANIFEST.json` describes the run, source outcomes, limits and evidence paths. Start with `INDEX.md` for reading order and caveats. Source IDs such as `S1` belong to that pack.

`evidence.json` holds canonical source and block records. `[S1#B2]` refers to block `B2` in source `S1`. Use the anchors emitted by the CLI. Anchor lookalikes in captured text are literal text.

Source Markdown marks web content as untrusted. A source with an injection flag can still contain useful evidence. Read only the material relevant to the claim. Use the source's outcome and diagnostics when the record is partial or inaccessible.

The `read` response can include a `next_cursor`. Keep the same run, source and token budget when continuing. Avoid loading all of `evidence.json` into the model.
