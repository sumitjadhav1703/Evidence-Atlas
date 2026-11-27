# Synthetic capture corpus

These 20 original fixtures cover both accepted offline input formats. `labels.json`
records the outcome, human-labeled ordered excerpts, and content that should be
excluded. The short excerpts test retained text without freezing the entire
extractor output. Additional assertions in `test_m1_capture.py` test structural,
security, and determinism contracts.

`meta-windows-1252.html`, `bom-priority.html`, `crlf.txt`, and `invalid-utf8.txt`
intentionally contain non-UTF-8 bytes, a BOM, CRLF, or invalid UTF-8, respectively.
