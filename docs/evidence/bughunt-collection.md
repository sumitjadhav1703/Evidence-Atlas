# Bug hunt 2026-12: collection (A4, A7, A9)

Branch `fix/bughunt-collection`, from `origin/main` at `e02b733`. Environment: macOS (Darwin 27.2.0, arm64), CPython 3.13.14, uv 0.12.5. Findings are described in [docs/audit/bug-hunt-2026-12.md](../audit/bug-hunt-2026-12.md).

## Findings

| ID | Fix | Regression tests | Before the fix | After |
| --- | --- | --- | --- | --- |
| A4 | `robots.parse_robots` sets `saw_rule` on every `Allow`/`Disallow` line before validating its value, so a rejected rule still ends the group's user-agent run. `_INVALID_RULE` no longer rejects a space; `_normalize` already percent-encodes it as `%20`, the form `url.raw_path_qs` carries, so rule and request paths match. | `test_m2_fetch.py::test_a4_a_rejected_rule_still_ends_its_group[/my files/, my-files/]`, `test_a4_a_rule_with_a_space_matches_the_encoded_path[/my files/x, /my%20files/x]` | `AssertionError: assert False` (page blocked by GPTBot's `Disallow: /`); `assert not True` (space rule ignored) | pass |
| A7 | `frontier.SeedScope.admits` admits `self.upgrades` (the `https` port-443 upgrade of an `http` seed on port 80) in `same-origin` mode as well as `seeds-only`. | `test_m2_frontier.py::test_a7_same_origin_admits_the_https_upgrade_of_an_http_seed`; `test_m2_fetch.py::test_a7_same_origin_admits_the_https_upgrade_of_an_http_seed[4 cases]` (end-to-end `collect` with a 301; other host and port 8443 stay `blocked_policy`) | `AssertionError: assert ['blocked_policy'] == ['ok']` | pass |
| A9 | `http_body.read_payload` returns an empty payload when an encoded body had no wire bytes, and strips NUL bytes after a finished gzip member before starting another. | `test_m2_fetch.py::test_a9_an_empty_encoded_body_is_an_empty_payload[gzip, deflate, identity]`, `test_a9_nul_padding_after_a_gzip_member_is_ignored[whole, bytewise]`, `test_a9_nul_padding_does_not_hide_a_corrupt_gzip_stream`, `test_a9_gzip_page_outcomes[empty, nul-padded]`, `test_a9_an_empty_gzip_robots_txt_has_no_rules` | `zlib.error: Error -3 while decompressing data: incorrect header check`; `assert 'network_error' == 'empty'`; `assert 'deferred' == 'ok'` | pass |

A4 also changed the randomized reference parser in `tests/test_m12_perf.py` (`_reference_parse_robots`) to the new rule handling, and added a space to `ROBOTS_PIECES` so rules and request paths with spaces are compared against the reference. Before that update, `test_robots_rules_and_decisions_match_the_reference` failed with `assert () == (_Rule(prefix... allow=False))`, because the old reference still let a rejected rule continue the group.

A9 notes: `br` is not in `ENCODINGS`, so it is reported as `unsupported_type` and has no empty-body path. The NUL strip runs only after a gzip member has ended, so a body of NULs alone, or NULs followed by other bytes, still raises `zlib.error`. Padding counts against the wire cap like any other byte, and every `decompress` call keeps its `max_length`; the existing decompression-bomb tests pass unchanged.

Handbook updates: `docs/security-model.md` (robots rule handling, `same-origin` upgrade, empty and NUL-padded bodies) and `docs/data-flow.md` (scope step 16).

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass, 159 files |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1704 passed, 19 skipped (1703 before this note existed; `test_docs_links.py::test_relative_links_resolve` adds a case for it) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/skill_scan.py --format text` | PASS, 17 files, 0 findings |
| `git diff origin/main --check` | clean |

The 19 skips are the suite's existing platform and optional-host skips; none is in the changed tests.

## Review round 1 fixes

Blocker: `SeedScope.upgrades` ignored the `http` seed's port, so seed `http://h.test:8080` let `same-origin` (and, already before this branch, `seeds-only`) admit `https://h.test` on port 443, a different origin. The upgrade set is now built only from `http` seeds on port 80, mapped to `https` on port 443. This narrows `seeds-only` too, as intended.

| Test | Before the fix | After |
| --- | --- | --- |
| `test_m2_frontier.py::test_review_only_a_port_80_http_seed_upgrades_to_https[same-origin, seeds-only]` | `AssertionError: assert not True` (`admits(URL('https://h.test/research'))` for seed `http://h.test:8080/research`) | pass |

The test also checks that the `:8080` seed's own origin is still admitted and that a plain `http` seed on port 80 still upgrades to `https` on 443.

Non-blocking: `docs/security-model.md` said any bytes after a gzip member other than NUL padding are an error, but a whole gzip member after the padding still decodes. The sentence now says so. `docs/data-flow.md` step 16, `docs/security-model.md` (Scope) and `CHANGELOG.md` now say an `http` seed on port 80 upgrades to its `https` URL on port 443.

Gates on `dde0734`:

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass, 160 files |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1706 passed, 19 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/skill_scan.py --format text` | PASS, 17 files, 0 findings |
| `git diff origin/main --check` | clean |

1706 is the earlier 1704 plus the two new parametrized frontier cases.

## Not tested

- Linux and Windows; CI covers them.
- Live sites. All HTTP is scripted or loopback.
- A space inside a robots.txt `User-agent` token or a tab inside a rule path; both are still rejected or truncated as before.
