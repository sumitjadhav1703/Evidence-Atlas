# Wave 1 · Task 1.2 · Robots groups, seeds-only scope, robots limits, netguard

Branch `fix/wave1-task2-robots-scope`, from `main` at `53596be` (the merge of PR #11). Findings H1, H2, M1, M3 and L1 from the [audit](../audit/evidence-atlas-audit.md). Ledger: [audit-ledger.md](audit-ledger.md).

Environment: macOS arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5, aiohttp 3.14.5, Claude Code 2.1.332.

## Baseline

On `53596be`, the offline suite gave 663 passed and 11 skipped, the loopback suite 5 passed, and `ruff check` passed.

## Regressions first

The new tests are in `tests/test_m2_fetch.py` and `tests/test_m2_frontier.py`. Before the fix, 22 of the 26 new cases failed. The 4 that passed are guards: consecutive `User-agent` lines still share one group, an explicit resolver stays owned by the caller, `same-domain` still admits sibling subdomains, and the M3 round-trip property.

| Finding | Observed failure before the fix |
| --- | --- |
| H1 | `User-agent: MJ12bot`, `360Spider`, `Baiduspider/2.0`, `GPTBot/1.0` and `AhrefsBot/7.0` did not start a new group. Their `Disallow: /research` was added to the `*` and `EvidenceAtlas` groups and blocked the page. That is 10 failing cases. |
| H2 | With `--scope seeds-only`, a seed on `www.atlas-fixture.co.uk` redirecting to `cdn.atlas-fixture.co.uk` was followed. The crawler requested `https://cdn.atlas-fixture.co.uk/robots.txt`, which was an unexpected request in the scripted fixture, at depth 0 and depth 1. `SeedScope("seeds-only").admits` accepted the sibling host, the apex domain and another port. |
| M1 | A robots.txt with `Disallow: /research` followed by more than 500 KiB of comments returned `deferred` instead of `blocked_robots`. HTTP 400, 405, 418 and 451 on robots.txt deferred the page instead of allowing it. |
| L1 | `https://192.88.99.1/research` was not blocked. `create_guarded_connector()` with no resolver never closed the `GuardedResolver` it created. |

## M3: not reproduced

The audit says `URL(source.final_url)` and `URL(aliases[-1])` in `crawl.py`, without `encoded=True`, could miss the alias table and parse the body-less `redirect_lookup` result as a blank source. The redirect chain and the stored final URLs are all `str()` of `guard_url()` results. A fuzz of 200,000 random paths and queries found no `guard_url()` output whose canonical key changes when re-parsed with or without `encoded=True`. The probe mixed `%2F`, `%7E`, `%41`, `%25`, `%3B`, `+`, `;`, non-ASCII and dot segments.

A collect probe also ran with a seed plus an alias that redirects to `/%7Euser` and to `/reading?x=%2F`. It fetched the target once and produced one `ok` source. `test_m3_guarded_urls_round_trip_to_the_same_canonical_key` pins the absolute-URL round trip, and the production code is unchanged.

Review corrected an overstatement in the first draft of this note. A *relative* `Location` with an encoded colon (`a%3Ab`) produces a guarded URL whose re-parsed canonical key differs (`a:b`). In that case `redirect_lookup` misses an already completed page and fetches it again. It does not hit and then produce a blank source, so the audit's failure still did not reproduce. The refetch is logged as R1 in the ledger and deferred to task 2.3, which owns `crawl.py` key handling.

## Change

- `robots.py`: every `User-agent` line that follows a rule resets the group, whether or not its token is one Evidence Atlas matches. A token is matched by its leading run of letters, `_` and `-`, as in Google's reference parser, so `GPTBot/1.0` names `gptbot` and `EvidenceAtlas/1.0` names this crawler. A token with no such prefix, such as `360Spider` or `*bot`, adds nothing to the group. `*` is the wildcard only on its own or before whitespace. Consecutive `User-agent` lines still form one group.
- `frontier.py`: `SeedScope` handles `seeds-only` explicitly. It admits only the seed origins (scheme, host, port), plus the `https` default-port upgrade of an `http` seed. `same-domain` and `same-origin` are unchanged. Followed links in `seeds-only` were already rejected as `seeds_only`. The redirect check for seeds now enforces the same boundary.
- `fetch.py` (robots status handling):
  - A client error other than 401, 403 or 429 allows all paths, as for 404 (RFC 9309, section 2.3.1.3). 401 and 403 stay `blocked_robots`, and 429 stays `deferred`.
  - A `size_capped` robots.txt is parsed from its retained 500 KiB prefix, cut at the last CR or LF so that a partial final line is dropped (RFC 9309, section 2.5).
- `netguard.py`:
  - `192.88.99.0/24` is denied.
  - `create_guarded_connector()` without a resolver returns a connector subclass that closes the resolver it created. A resolver passed in by the caller stays the caller's to close, which matches aiohttp's ownership rule and what `Fetcher` does.

## Review

The first read-only `semantic_reviewer` pass returned REQUEST_CHANGES with two blocking findings. Both were confirmed and fixed with regressions, which failed before the fix:

1. **An oversized robots.txt with CR-only line endings became allow-all**, because the cut used only the last LF. A CRLF file cut between `\r` and `\n` also lost its final complete rule. The cut now uses the later of the last CR and the last LF. Covered by `test_m1_oversized_robots_with_cr_line_endings_keeps_its_rules` and `test_m1_crlf_cut_between_cr_and_lf_keeps_the_complete_rule`.
2. **A later `User-agent: EvidenceAtlas/1.0` group was dropped.** On `main` its `Disallow: /` had leaked into `*` and still blocked the page. The new reset lost it. Tokens are now matched by their leading letters. Covered by `test_h1_versioned_own_token_in_a_later_group_still_applies`.

The reviewer's non-blocking notes were also applied. The M3 wording was corrected, R1 was logged, and HTTP 402 is now in the CHANGELOG and the client-error test.

The second review returned REQUEST_CHANGES with one blocking finding. The prefix regex read any value starting with `*` as the wildcard. That merged a `User-agent: *bot` group into `*`, and its `Allow: /research` then overrode the wildcard's `Disallow`, which is fail-open. `*` now counts only on its own or before whitespace, as in RFC 9309 and Google's parser. `test_h1_star_prefixed_tokens_are_not_the_wildcard` covers it, with two cases that fail on the previous commit. The reviewer also asked for wording corrections, and those are applied.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 699 passed, 11 skipped (same 11 skips as baseline) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS |
| `python3 tools/determinism_manifest.py` | 24 cases, identical to baseline |
| `uv build` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |
| `claude plugin validate .` | passed |

## Untested

- Windows and Linux lanes run only in CI.
- The seeds-only redirect is tested with the scripted request fixture rather than the loopback HTTP server. The loopback suite cannot serve two hostnames on one registrable public-suffix domain.

## Review verdict

The third read-only `semantic_reviewer` pass returned **APPROVE** with no blocking findings, at `906f152`. It reran the suites and got the same counts. Its probes of robots group handling, robots status handling (5xx error bodies are never parsed as rules), seeds-only ports and the connector lifecycle found no fail-open path.

One non-blocking note was applied afterwards. The wildcard lookahead is now ASCII space or tab, so `*` followed by a no-break space is not read as the wildcard. A test case covers it.

The other notes need no change:
- An `http` seed on a non-default port also admits `https` on port 443 of the same host. This stays on one host.
- The M3 and R1 records were confirmed.

CI on the 12 OS/Python lanes is recorded in the pull request.
