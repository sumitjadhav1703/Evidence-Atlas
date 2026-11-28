# Verification gates

Run these checks from the repository root with the locked dependencies. The default suite uses controlled inputs. The real HTTP fixture accepts only loopback requests and uses temporary run directories.

```sh
uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py
uv run --locked pytest -q -W error tests/test_m2_collect.py
python3 tools/check_release_lock.py
python3 tools/skill_scan.py --format text
git diff --check
```

The loopback suite reports skips when its fixture cannot bind locally. Rerun on an authorized loopback-capable runner when collection changes. Count skips separately.

| Change | Required scenarios |
| --- | --- |
| Capture, schema, or export | HTML and text decoding, supported structure and links, exact table cell text and spans, stable anchors, explicit resource limits, fixed-clock output, inert Markdown and DOCX, and compatibility with current packs. |
| Citations or reads | Bare anchors, verbatim adjacent quotes, incorrect quotes and anchors, approximate suggestions, bounded paging, and the seeded 100-error detection metric. |
| Network or scheduling | Connect-time IP policy, TLS hostname validation, redirect and robots checks, request and decoded-byte limits, Retry-After, slow-origin fairness, shared hops, cancellation, and crash resume without refetching completed observations. |
| Setup, Doctor, uninstall or package | Fresh profile, no-write preview, offline fixture, version parity, corrupt state, edited files, backup and quarantine, hardlink and symlink containment, upgrade, and scoped uninstall that never removes modified or unrelated files. Compare wheel skill bytes to canonical sources. |
| Release | Installed, hash-locked binary wheels on all existing OS/Python lanes. Compare fixed-clock evidence bytes across lanes. Verify the dependency and skill reports, release checksums, artifact contents, and documented host sessions. |

For changed behavior the verifier runs a focused regression before implementation and observes its intended failure. A completion record includes the commit, Python and OS versions, commands, results, skips, and independent review. For host checks, record the exact host version and whether the test covered install, discovery, or authenticated end-to-end use. Use the evidence directory for sanitized logs and keep local profile contents out of Git.
