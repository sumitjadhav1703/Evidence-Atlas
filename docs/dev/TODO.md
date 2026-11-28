# Open follow-ups

## Record a 20-second demo GIF

The README shows a text example of a caught quote. Replace or supplement it with a short GIF once it can be recorded from real CLI output.

- Content: capture `tests/fixtures/m1/article.html`, show `S1#B4`, run `eatlas check` on a report with a made-up quote (`99 mm`) and show `quote_mismatch` with exit code 4, then fix the quote and show `verified` with exit code 0.
- How: `uv run --locked python bench/demo.py` records `docs/assets/demo-transcript.txt` through a pseudo-terminal, and `uv run --script bench/render_gif.py` renders `docs/assets/demo.gif` from it with its own pinned Pillow. Extend the frame durations in `render_gif` in `bench/render_gif.py` so the whole animation lasts about 20 seconds, and keep it under 300 KB (checked by `tests/test_m4_bench_demo.py`).
- Where: embed `docs/assets/demo.gif` under the first paragraph of `README.md`, keep the text example below it for readers without images, and update `tests/test_distribution_readme.py`, which currently rejects a GIF in the README.

## Re-export `requirements-release.txt` on Dependabot uv pull requests

Dependabot updates `uv.lock` but not the hash-pinned `requirements-release.txt`, so each uv update PR fails `tools/check_release_lock.py` until someone runs `uv export --locked --no-dev --no-emit-project --no-header --output-file requirements-release.txt` on the PR branch and pushes the result. A small workflow could do this automatically later.

## Add a plugin listing icon

`claude plugin validate ./plugins/evidence-atlas` warns `ICON_MISSING`. Add a square PNG (512 to 2048 px, under 2 MB) at `plugins/evidence-atlas/.claude-plugin/icon.png` before submitting to a plugin directory. The first icon saved there becomes the listing icon permanently.
