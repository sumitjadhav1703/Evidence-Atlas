# Open follow-ups

## Record a 20-second demo GIF

The README shows a text example of a caught quote. Replace or supplement it with a short GIF once it can be recorded from real CLI output.

- Content: capture `tests/fixtures/m1/article.html`, show `S1#B4`, run `eatlas check` on a report with a made-up quote (`99 mm`) and show `quote_mismatch` with exit code 4, then fix the quote and show `verified` with exit code 0.
- How: `uv run --locked --group bench python bench/demo.py` records `docs/assets/demo-transcript.txt` through a pseudo-terminal and renders `docs/assets/demo.gif`. Extend the frame durations in `render_gif` so the whole animation lasts about 20 seconds, and keep it under 300 KB (checked by `tests/test_m4_bench_demo.py`).
- Where: embed `docs/assets/demo.gif` under the first paragraph of `README.md`, keep the text example below it for readers without images, and update `tests/test_distribution_readme.py`, which currently rejects a GIF in the README.
