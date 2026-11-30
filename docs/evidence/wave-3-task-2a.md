# Wave 3 · Task 3.2a · Fetch retries, fuzzy suggestions and DOCX export

Branch `fix/wave3-task2a-fetch-check-docx`, from `main` at `d27efa0`. Findings M2, M10 and L7, plus audit section 8.A items 5 (F-05: retry with jitter, per-origin circuit breaker, robots failure TTL) and 6 (F-06: DOCX table and style fallback), from the [audit](../audit/evidence-atlas-audit.md).

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5. All network tests use scripted in-process requests or the existing loopback fixture. Nothing reaches a real host.

## Baseline

On `d27efa0`, the offline suite gave 1357 passed and 14 skipped. The loopback suite gave 5 passed.

## Regressions first

New tests are in `tests/test_m11_fetch_resilience.py` (fetch), `tests/test_m11_docx.py` (DOCX) and a marked section at the end of `tests/test_m2_citations.py` (M10). The fetch tests drive `Fetcher` with a scripted transport and a fake monotonic clock that moves only when the fetcher sleeps. On unmodified `src/`, 42 of the 59 new cases failed. The other 17 passed and stay as guards.

| Finding | Test | Observed failure before the fix |
| --- | --- | --- |
| M2 | `test_m2_unavailable_reply_is_not_reused_by_a_later_fetch` | The 503 stayed in `_recent_replies`. A second fetch 20 s later reused it without a request: `assert 'deferred' == 'ok'`. |
| M2 | `test_m2_cached_redirect_does_not_sleep_a_stale_retry_after` | The cached redirect replayed its relative `Retry-After: 5`: `assert [5.0, 5.0] == [5]`. |
| F-05 | `test_f05_retryable_statuses_are_retried_with_jittered_backoff[429,500,502,503,504]` | No retry without `Retry-After`: `assert 'deferred' == 'ok'` (5 cases). |
| F-05 | `test_f05_backoff_uses_the_injected_random_source[…]` | `TypeError: Fetcher.__init__() got an unexpected keyword argument 'jitter'` (2 cases). |
| F-05 | `test_f05_transient_transport_errors_are_retried[server-timeout,connector,dns,disconnected,reset,payload,payload-in-body]` | One attempt only: `assert 'network_error' == 'ok'` (7 cases). |
| F-05 | `test_f05_attempts_are_capped_at_three` | `assert 1 == 3` page requests. |
| F-05 | `test_f05_retry_waits_for_the_larger_of_retry_after_and_backoff[0-0.25]` | `Retry-After: 0` retried with no wait (`ValueError: not enough values to unpack`). |
| F-05 | `test_f05_transport_retry_that_would_pass_the_deadline_is_deferred` | `assert 'network_error' == 'deferred'`. |
| F-05 | `test_f05_retry_does_not_bypass_robots_on_a_later_redirect` | No retry, so the page stayed `deferred` (`assert 'deferred' == 'blocked_robots'`). The test now guards that the retried hop's redirect is still checked against robots.txt. |
| F-05 | `test_f05_shared_hop_retries_once_for_concurrent_callers` | `assert ['deferred', 'deferred'] == ['ok', 'ok']`. |
| F-05 | `test_f05_cancelling_during_backoff_sends_no_further_request` | No backoff sleep ever started: `TimeoutError` waiting for it. |
| F-05 | `test_f05_breaker_opens_after_three_failures_and_fails_fast` | No breaker: the next page on the origin was requested (`AssertionError: Unexpected request: https://evidence.test/other`). |
| F-05 | `test_f05_half_open_breaker_admits_one_probe_and_closes_on_success`, `test_f05_failed_probe_reopens_the_breaker` | `AssertionError: Unexpected request: https://evidence.test/two`. |
| F-05 | `test_f05_open_origin_fails_fast_without_waiting_for_a_shared_slot` | With one global slot busy, the request queued for it: `TimeoutError` after 1 s. |
| F-05 | `test_f05_retries_against_a_failing_origin_stay_bounded` | Six pages on a failing origin sent `6` requests (`assert 6 <= 4`). |
| F-05 | `test_f05_transient_robots_failure_expires_after_ten_seconds` | A robots.txt failure deferred the origin for the whole run: the third result stayed `deferred`. |
| F-05 | `test_f05_robots_outage_recovers_after_the_breaker_reopens` | Same: robots.txt was never fetched again. |
| M10 | `test_m10_each_mismatched_quote_gets_its_own_suggestion` | The first quote used the 1,024-comparison report budget: `['S1#B2', None, None, None, None, None]`. |
| M10 | `test_m10_quote_beyond_the_first_640_characters_gets_a_suggestion` | `approximate` was `None` (`TypeError: 'NoneType' object is not subscriptable`). |
| M10 | `test_m10_windows_one_word_longer_or_shorter_are_compared[dropped-word,added-word]` | Only windows of the quote's word count were tried: `assert None is not None` (2 cases). |
| F-06 | `test_f06_merge_error_falls_back_to_labeled_cells[ValueError,IndexError,KeyError,RecursionError]` | The merge error escaped `evidence_docx` (4 cases). |
| F-06 | `test_f06_missing_styles_fall_back_to_normal` | `KeyError: "no style with name 'List Bullet'"`. |
| L7 | `test_l7_docx_includes_urls_fetch_time_and_injection_warning` | The source section held only `Outcome: ok`. |
| L7 | `test_l7_offline_source_metadata_has_no_url_lines` | No `Fetched at:` line. |
| L7 | `test_l7_inline_marks_become_inert_run_formatting` | One run per block, so no `bold` run (`KeyError: 'bold'`). |
| L7 | `test_l7_marked_text_in_table_cells_keeps_header_bold` | No italic run in the header cell (`assert [] == [True]`). |

These cases passed before the fix and stay as guards (NOT_REPRODUCED):

- `test_f05_policy_tls_and_body_errors_are_never_retried[policy,policy-wrapped,invalid-url,certificate,tls,tls-in-connector,fingerprint,zlib,os-error]` (9 cases). The old code never retried any error. Each case still sends exactly one request.
- `test_f05_retry_waits_for_the_larger_of_retry_after_and_backoff[4-4]`, `test_f05_status_retries_stop_before_the_deadline`, `test_f05_cancelled_probe_releases_the_half_open_slot`, `test_f05_robots_access_errors_stay_blocked_after_the_ttl[401,403]` and `test_f05_robots_retry_after_beyond_the_deadline_is_not_refetched`.
- `test_m10_adversarial_report_stays_bounded_and_advisory`: 3,000 mismatched quotes against 80 blocks of 400 words from a 5-word vocabulary. It finished in 1.3 s before the change (the old report budget ran out after one quote) and in 2.0 s after, against a 15 s bound. The review showed that its vote budget ran out before the comparison cap, and replaced it (see [Review](#review)).
- `test_l7_docx_bytes_are_stable_for_a_fixed_clock`.

## Change

- `fetch.py`
  - M2: `_page_reply` no longer stores 429 or 5xx replies in `_recent_replies`. `_attempt_with_retry` returns the reply with the absolute monotonic time its `Retry-After` ends, and `_follow` sleeps only for what is left, so a reused redirect does not wait again.
  - F-05 retries: at most 3 attempts per hop for 429, 500, 502, 503 and 504, any other 5xx with a usable `Retry-After` (the old single-retry behavior), and transport errors accepted by `_transient_error`: `ServerTimeoutError`, `ClientConnectionError` (including `ClientConnectorError` and `ClientConnectorDNSError`) and `ClientPayloadError`. `ClientSSLError` (certificate and TLS), `ServerFingerprintMismatch`, and any error whose cause chain or `os_error` is `PolicyBlocked` or `ssl.SSLError` are not retried. Plain `OSError`, `InvalidURL` and `zlib.error` are not retried either.
  - Backoff is `min(8.0, 0.5 * 2**attempt) * uniform(0.5, 1.0)`, the formula in the audit. I chose it over full jitter (`uniform(0, cap)`) because its floor of half the step means a retry is never sent back to back. The wait is the larger of the backoff and `Retry-After`. A wait that would reach the run deadline is not started: a status reply keeps its `deferred` outcome, and a transport error becomes `deferred` with `A retry would exceed the run deadline`. The random source is a new `jitter` argument of `Fetcher` (default `random.random`), next to the existing `monotonic` and `sleep` hooks.
  - Circuit breaker on `_Origin` (`failures`, `open_until`, `probing`): a 429 or 5xx reply or a retryable transport error counts as a failure, and any other reply resets the count. At 3 failures the origin is open for 15 s. `_attempt` checks the breaker before the origin slot, again before the global slot, and claims the single half-open probe inside the global slot with no `await` before the exchange. An open origin raises `_CircuitOpen`, which `fetch` reports as `deferred` with `The origin circuit breaker is open after repeated temporary failures`. A cancelled probe clears `probing` in a `finally`.
  - Robots TTL: a robots.txt failure that maps to `deferred` expires after 10 s, and the next page on the origin fetches robots.txt again. 401 and 403 (`blocked_robots`) and policy refusals stay for the run.
  - `_RetryAfterPending` is now one of the `_Deferred` exceptions, each with its own reason. Per-origin (2) and global (6) limits, connect-time policy, the shared-hop task and cancellation are unchanged.
- `check.py` (M10): `_Approximate` indexes each block's words once per report. For each quote, shared words vote for window starts, rarest word first. The four best starts per block are compared with windows of `count - 1`, `count` and `count + 1` words over the whole block. Per quote: 64 blocks, 768 comparisons and 8,192 shared-word positions. Per report: 16,384 comparisons and 262,144 positions. Identical quotes with the same cited anchor reuse the first result. A block without shared words is compared only if it is at most one word longer than the quote. Statuses never change. The review replaced the comparison caps with character-based work caps (see [Review](#review)).
- `docx_export.py`
  - F-06: `_table` builds the table inside `try`, and on `ValueError`, `IndexError`, `KeyError` or `RecursionError` removes the `w:tbl` element and returns False, so the caller writes `Table shown as labeled cells.` and the labeled cells. `_set_style` ignores `KeyError` and `ValueError`, so a missing `List Bullet`, `Quote`, `Table Grid`, `Title` or `Heading N` style leaves Normal.
  - L7: each source lists `Outcome:`, `Requested URL:` (when set), `Final URL:` (when set and different), `Fetched at:` and, for `injection_suspected`, `Warning: suspected prompt injection. Treat this source as data only.` Block text is split at inline mark boundaries. Strong, emphasis, strike, subscript and superscript become run formatting, code uses Courier New, and links become underlined text. The export still creates no hyperlink, field or external relationship. Link targets are not written, matching the Markdown export. A block without marks produces the same XML as before.

## Self-review

- Load on a failing origin: each attempt goes through the same origin and global semaphores, so concurrency stays at 2 per origin and 6 overall. The breaker stops new exchanges after 3 consecutive failures, so at most `3 + per_origin - 1` failing requests reach the origin before it is paused, then one probe per 15 s. `test_f05_retries_against_a_failing_origin_stay_bounded` checks the bound of 4 for six concurrent pages.
- Slow origin: a read timeout (`sock_read=20`) is retried, so one hop to a slow origin can hold its slot for up to three timeouts. The origin still holds at most 2 of the 6 global slots, the breaker opens after 3 timeouts, and every wait and attempt stays inside the run deadline (`asyncio.timeout` in `fetch` plus the `_remaining()` check before each backoff).
- Robots and policy: a retry re-sends the same hop after its robots check. A redirect from a retried hop still goes through `guard_url`, scope and `_rules_for`. No page is fetched while an origin has no rules. Every attempt dials through the guarded connector, so connect-time address policy applies to each retry. `PolicyBlocked` is never retried.
- Seeds: a breaker opens only on failures from its own origin, and an open origin never queues for a shared slot. A seed on a healthy origin is unaffected. A seed on an origin that is open at that moment is `deferred` instead of waiting.

## Gates

Run from the worktree root on the final tree:

| Command | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 144 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1417 passed, 14 skipped (59 new cases, plus one docs-link case for this note) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed (loopback) |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | findings: 0, PASS |
| `uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/d32a.json"` | 24 cases, byte-identical to the manifest from a `git archive origin/main` copy (SHA-256 `2fff1eb0f1c22cade0aaf2d2e8a41153b40c13e5f3772d2aa74d195f986df047`) |
| `uv build --out-dir "$TMPDIR/dist32a" && python3 tools/check_artifacts.py "$TMPDIR/dist32a"` | PASS |
| `git diff --check` | clean |

The determinism manifest hashes capture packs only, and this task does not change capture. DOCX bytes are not in the manifest. They differ from `main` because of the new metadata lines and runs, and `test_l7_docx_bytes_are_stable_for_a_fixed_clock` checks that two fixed-clock captures export to identical bytes.

## Review

The read-only review approved with notes. Each note below was applied with the regression written and run first where behavior changed.

### Fuzzy CPU (M10)

The reviewer measured `eatlas check --fuzzy 0.01` at 32.2 s on `b234099` against 3.5 s on `main` (1.9 s without `--fuzzy`), on 120 blocks of two-letter words and 4,000 distinct 160-character quotes. The exact input was not in the review, so I rebuilt it: 120 blocks of 100 words drawn from the 36 two-letter words over `a`–`f`, and 4,000 distinct 53-word (158-character) quotes, each cited to a block it does not match (`random.Random(20240)`). On this machine, two runs each of the CLI:

| Tree | `--fuzzy 0.01` | Without `--fuzzy` |
| --- | --- | --- |
| `b234099` (before) | 15.5 s, 15.7 s | 0.5 s |
| `origin/main` | 1.46 s, 1.45 s | |
| This change | 1.12 s, 1.15 s | 0.5 s |

Five other shapes were also faster than `main` after the change, by 0.22 to 0.46 s: vocabularies of 4 two-letter words (100 and 400 words per block), 16 and 676 (100 words per block), and 64 (200 words per block). Under `cProfile`, 30.5 of 32.8 s on `b234099` was 16,366 `SequenceMatcher.ratio()` calls, each about 158 by 160 characters. The comparison cap counted calls, not their cost, and on low-entropy text one `ratio()` costs about `len(a) * len(b)` dictionary lookups.

Change in `check.py`: `_MAX_FUZZY_COMPARISONS` and `_MAX_FUZZY_REPORT_COMPARISONS` are replaced by work budgets counted in characters. A pre-check costs `len(a) + len(b)` and a `ratio()` costs `len(a) * len(b)`. The budget is 2^20 per quote (`_MAX_FUZZY_WORK`, about 40 full-size `ratio()` calls) and 2^24 per report (`_MAX_FUZZY_REPORT_WORK`), below the 1,024 × 160 × 160 = 26,214,400 that `main` allowed. Each window passes `real_quick_ratio()` and then `quick_ratio()` before `ratio()`. Both are upper bounds on `ratio()`, so pruning never drops a better match. A window the budget cannot pay for ends that quote's search. The vote budgets, the 64-block limit and the window shapes are unchanged.

| Test | Before the fix (`b234099`) |
| --- | --- |
| `test_m10_low_entropy_report_reaches_the_cap_quickly` (replaces `test_m10_adversarial_report_stays_bounded_and_advisory`) | FAILED: fuzzy 15.73 s against a bound of `4 × 0.40 + 4` s (plain run 0.40 s). It also asserts that statuses and counts equal the run without `--fuzzy`, and that early quotes get suggestions and the last does not, so the cap is reached. After: 1.47 s for the whole test. |
| `test_m10_fuzzy_ratio_work_is_capped_per_report` | FAILED: 16,378 `ratio()` calls costing 402,035,266 character pairs against the 26,214,400 bound. The test counts `len(a) * len(b)` per call through a `SequenceMatcher` subclass, so it does not depend on machine speed. |

The M10 behavior tests (`test_m10_each_mismatched_quote_gets_its_own_suggestion`, `test_m10_quote_beyond_the_first_640_characters_gets_a_suggestion`, `test_m10_windows_one_word_longer_or_shorter_are_compared[dropped-word,added-word]`) pass unchanged. On a larger synthetic report (64 blocks of 300 random-syllable words, 2,000 mismatched quotes of 4 to 20 words), 169 quotes got a suggestion in 1.0 s, against 32 in 0.7 s on `b234099`. Every suggestion named the cited block. On the low-entropy input, 16 quotes got a suggestion, against 25 on `b234099`.

### Docs

- `docs/architecture.md`: the `fetch.py` row now lists retries and the breaker, and the "Planned" item for task 3.2a is removed.
- `docs/security-model.md`: the breaker bound holds only for consecutive failures. An origin that alternates failures and successes is never paused, but each hop still gets at most 3 attempts, so up to 18 page requests per URL across 6 hops.
- `docs/data-flow.md`: an error that is not temporary (`PolicyBlocked`, `InvalidURL`, TLS, other `OSError`, `zlib.error`) neither counts as a failure nor resets the count. I kept the code and documented it: a half-open probe that ends in such an error frees the probe slot and leaves the breaker half-open, so the next request becomes the next probe at once. Closing the breaker on such an error would treat an unrelated refusal as proof of recovery, and reopening it would let a policy refusal pause a healthy origin. The fuzzy bounds there and in `docs/cli-and-mcp.md` now describe the work budgets.
- `test_f05_probe_with_a_non_temporary_error_leaves_the_breaker_half_open[policy,invalid-url,zlib]` pins this behavior. After the error, with no time passing, a second probe is sent, a concurrent request fails fast with the breaker reason and is never sent, and the second probe's success closes the breaker. It passed before the docs change (3 cases, NOT_REPRODUCED: the test guards existing behavior).

### DOCX `InvalidSpanError` (F-06)

`docx.exceptions.InvalidSpanError` exists in the locked python-docx 1.2.0 and derives from `PythonDocxError`, not `ValueError`. It is now in `_TABLE_ERRORS`. `_grid_size` already refuses overlapping and out-of-order spans, and 20,000 random valid layouts of up to 4 × 4 merged without error, so a captured pack is not known to reach it. The catch is defensive.

| Test | Before the fix |
| --- | --- |
| `test_f06_merge_error_falls_back_to_labeled_cells[InvalidSpanError]` | FAILED: `docx.exceptions.InvalidSpanError: synthetic merge failure` escaped `evidence_docx`. |
| `test_f06_non_rectangular_merge_falls_back_to_labeled_cells` | FAILED: `docx.exceptions.InvalidSpanError: requested span not rectangular`. The test disables `_grid_size` and moves one header onto a cell another header already merged, so python-docx's own span check raises. |

### Gates after the review

Run from the worktree root on the final tree:

| Command | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 144 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1423 passed, 14 skipped (6 more than before the review: 2 M10 tests replacing 1, 3 probe cases, 2 DOCX cases) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed (loopback) |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | findings: 0, PASS |
| `uv run --locked python tools/determinism_manifest.py` | 24 cases, byte-identical to the manifest from a `git archive origin/main` copy (SHA-256 `2fff1eb0f1c22cade0aaf2d2e8a41153b40c13e5f3772d2aa74d195f986df047`) |
| `uv build --out-dir "$TMPDIR/…/dist" && python3 tools/check_artifacts.py "$TMPDIR/…/dist"` | PASS |
| `git diff --check` | clean |

## Not tested

- Real aiohttp exceptions from a live TLS handshake or DNS failure. The tests construct the exception types directly.
- A multi-address dial in which aiohappyeyeballs folds a `PolicyBlocked` and an `OSError` into one `OSError("Multiple exceptions: …")`. aiohttp then raises `ClientConnectorError`, which is retried. Each retry re-runs the guarded resolver and socket check, so policy still holds, but the attempt is spent.
- Windows and Linux lanes, and Python 3.11 and 3.12. CI covers them.
- The reviewer's exact fuzzy input and machine. The timings above come from a rebuilt input of the same shape on this machine.
- Natural prose packs at scale: the work model is calibrated on low-entropy text, where `ratio()` is slowest per character pair.
