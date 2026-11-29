"""Task 2.3: per-URL wave isolation, self-healing resume and redirect keys."""

import asyncio
import errno
import json
import os
from collections import Counter
from contextlib import asynccontextmanager

import pytest
from test_m2_fetch import ORIGIN, ROBOTS, Response

ALPHA = f"{ORIGIN}/alpha"
BETA = f"{ORIGIN}/beta"
WET_A = f"{ORIGIN}/wetlands-a"
WET_B = f"{ORIGIN}/wetlands-b"
PAGES = {
    ALPHA: b"<html><body><main><p>Wetland birds are counted at alpha.</p>"
    b'<p><a href="/wetlands-a">Wetlands bird station A</a></p></main></body></html>',
    BETA: b"<html><body><main><p>Wetland birds are counted at beta.</p>"
    b'<p><a href="/wetlands-b">Wetlands bird station B</a></p></main></body></html>',
    WET_A: b"<p>Synthetic wetland station A reading.</p>",
    WET_B: b"<p>Synthetic wetland station B reading.</p>",
}


def _settings(seeds, *, depth=1, max_urls=4):
    from evidence_atlas.crawl import Seed, Settings

    return Settings(
        mode="collect",
        seeds=[Seed(url=url, why="Synthetic seed") for url in seeds],
        topic="wetlands birds",
        scope="same-domain",
        depth=depth,
        max_urls=max_urls,
        max_bytes=5_000_000,
    )


def _stage(run):
    from evidence_atlas.collection_state import stage_path

    return stage_path(run)


def _interrupt(monkeypatch, run, calls, *, hold, saved=()):
    """Start a two-wave collect, stall on ``hold`` and cancel the process.

    Cancellation happens once ``hold`` is requested and every URL in
    ``saved`` has a durable observation file.
    """
    from evidence_atlas import crawl

    write = crawl.atomic_write

    async def exercise():
        held = asyncio.Event()
        written = set()
        done = asyncio.Event()

        def observe(path, data):
            write(path, data)
            if path.parent.name == "observations":
                written.add(json.loads(data)["url"])
                if set(saved) <= written:
                    done.set()

        monkeypatch.setattr(crawl, "atomic_write", observe)
        if not saved:
            done.set()

        @asynccontextmanager
        async def request(url):
            address = str(url)
            calls[address] += 1
            if address == ROBOTS:
                yield Response(404)
                return
            if address == hold:
                held.set()
                await asyncio.Event().wait()
            yield Response(data=PAGES[address])

        task = asyncio.create_task(
            crawl.collect(
                run, _settings([ALPHA, BETA]), mode="collect", request=request
            )
        )
        try:
            await asyncio.wait_for(held.wait(), timeout=3)
            await asyncio.wait_for(done.wait(), timeout=3)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        monkeypatch.setattr(crawl, "atomic_write", write)

    asyncio.run(exercise())
    assert not run.exists()


def _resume(run, calls, pages=PAGES):
    from evidence_atlas import crawl

    @asynccontextmanager
    async def request(url):
        address = str(url)
        calls[address] += 1
        if address == ROBOTS:
            yield Response(404)
            return
        yield Response(data=pages[address])

    async def exercise():
        return await asyncio.wait_for(
            crawl.collect(run, None, mode="collect", request=request), timeout=5
        )

    return asyncio.run(exercise())


# --- F-01: one failing URL never aborts the wave ------------------------------


def _four_url_wave(monkeypatch, tmp_path, error):
    from evidence_atlas import crawl

    urls = [f"{ORIGIN}/reading-{number}" for number in range(1, 5)]
    capture = crawl.capture_source

    def failing_capture(*args, **kwargs):
        if kwargs["requested_url"] == urls[1]:
            raise error
        return capture(*args, **kwargs)

    monkeypatch.setattr(crawl, "capture_source", failing_capture)

    @asynccontextmanager
    async def request(url):
        if str(url) == ROBOTS:
            yield Response(404)
            return
        yield Response(data=b"<p>Synthetic wetland reading.</p>")

    run = tmp_path / "isolated wave"

    async def exercise():
        return await asyncio.wait_for(
            crawl.collect(
                run,
                _settings(urls, depth=0, max_urls=4),
                mode="collect",
                request=request,
            ),
            timeout=5,
        )

    return run, urls, exercise


def test_f01_unexpected_error_for_one_url_is_isolated(monkeypatch, tmp_path) -> None:
    from evidence_atlas.crawl import exit_status

    run, urls, exercise = _four_url_wave(
        monkeypatch, tmp_path, RuntimeError("synthetic parser crash")
    )

    _, evidence = asyncio.run(exercise())

    assert [(s.requested_url, s.outcome) for s in evidence.sources] == [
        (urls[0], "ok"),
        (urls[1], "network_error"),
        (urls[2], "ok"),
        (urls[3], "ok"),
    ]
    failed = evidence.sources[1]
    assert [d.code for d in failed.diagnostics] == ["capture_exception"]
    assert failed.diagnostics[0].message == "Capture failed unexpectedly (RuntimeError)"
    assert failed.blocks == []
    assert exit_status(evidence) == 3
    published = json.loads((run / "evidence.json").read_bytes())["sources"][1]
    assert published["diagnostics"][0]["code"] == "capture_exception"


def test_f01_policy_error_is_isolated_but_never_recorded_as_ok(
    monkeypatch, tmp_path
) -> None:
    from evidence_atlas.netguard import PolicyBlocked

    _, _, exercise = _four_url_wave(
        monkeypatch, tmp_path, PolicyBlocked("synthetic policy refusal")
    )

    _, evidence = asyncio.run(exercise())

    outcomes = [source.outcome for source in evidence.sources]
    assert outcomes == ["ok", "blocked_policy", "ok", "ok"]
    assert evidence.sources[1].diagnostics[0].code == "capture_exception"


@pytest.mark.parametrize(
    "error",
    [
        asyncio.CancelledError(),
        MemoryError(),
        OSError(errno.ENOSPC, "No space left on device"),
    ],
    ids=["cancelled", "memory", "enospc"],
)
def test_f01_fatal_errors_still_abort_the_wave(monkeypatch, tmp_path, error) -> None:
    run, _, exercise = _four_url_wave(monkeypatch, tmp_path, error)

    with pytest.raises(type(error)):
        asyncio.run(exercise())

    assert not run.exists()


# --- SH-03: dual-generation checkpoint and self-healing resume ----------------


def test_sh03_checkpoint_keeps_a_backup_generation(monkeypatch, tmp_path) -> None:
    from evidence_atlas.crawl import Checkpoint

    run = tmp_path / "backup run"
    _interrupt(monkeypatch, run, Counter(), hold=WET_B)

    backup = _stage(run) / "run.json.bak"
    assert backup.is_file()
    Checkpoint.model_validate_json(backup.read_bytes())


@pytest.mark.parametrize(
    "damage", [b"", b'{"schema_version": 1, "collect'], ids=["empty", "truncated"]
)
def test_sh03_corrupt_run_json_falls_back_to_backup_without_refetching(
    monkeypatch, tmp_path, damage
) -> None:
    run = tmp_path / "corrupt checkpoint"
    calls = Counter()
    _interrupt(monkeypatch, run, calls, hold=WET_B, saved=(WET_A,))
    (_stage(run) / "run.json").write_bytes(damage)

    _, evidence = _resume(run, calls)

    assert calls == {ROBOTS: 2, ALPHA: 1, BETA: 1, WET_A: 1, WET_B: 2}
    assert [s.requested_url for s in evidence.sources] == [ALPHA, BETA, WET_A, WET_B]
    assert not _stage(run).exists()


def test_sh03_reading_a_corrupt_checkpoint_repairs_it_from_backup(
    monkeypatch, tmp_path
) -> None:
    from evidence_atlas import crawl
    from evidence_atlas.collection_state import locked

    run = tmp_path / "repair checkpoint"
    _interrupt(monkeypatch, run, Counter(), hold=WET_B)
    stage = _stage(run)
    (stage / "run.json").write_bytes(b"{not json")

    with locked(stage):
        checkpoint = crawl._read_checkpoint(stage / "run.json", backup=True)

    assert (stage / "run.json").read_bytes() == (stage / "run.json.bak").read_bytes()
    assert checkpoint.status == "collecting"


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_sh03_symlinked_checkpoint_is_refused_not_repaired(
    monkeypatch, tmp_path
) -> None:
    run = tmp_path / "symlinked checkpoint"
    _interrupt(monkeypatch, run, Counter(), hold=WET_B)
    stage = _stage(run)
    outside = tmp_path / "outside.json"
    outside.write_bytes((stage / "run.json").read_bytes())
    (stage / "run.json").unlink()
    (stage / "run.json").symlink_to(outside)

    with pytest.raises(ValueError, match="Symbolic links"):
        _resume(run, Counter())

    assert (stage / "run.json").is_symlink()


@pytest.mark.parametrize(
    "damage",
    [b"", b'{"url": "https://evidence.test/alpha", "sour'],
    ids=["empty", "truncated"],
)
def test_sh03_corrupt_observation_is_refetched_and_valid_ones_are_not(
    monkeypatch, tmp_path, damage
) -> None:
    run = tmp_path / "corrupt observation"
    calls = Counter()
    _interrupt(monkeypatch, run, calls, hold=WET_B, saved=(WET_A,))
    (_stage(run) / "observations" / "1.json").write_bytes(damage)

    _, evidence = _resume(run, calls)

    # Only the damaged page and the page that never finished are fetched again.
    assert calls == {ROBOTS: 2, ALPHA: 2, BETA: 1, WET_A: 1, WET_B: 2}
    assert [s.requested_url for s in evidence.sources] == [ALPHA, BETA, WET_A, WET_B]
    assert {s.outcome for s in evidence.sources} == {"ok"}


def test_sh03_missing_finished_observation_truncates_and_refetches_the_tail(
    monkeypatch, tmp_path
) -> None:
    run = tmp_path / "missing observation"
    calls = Counter()
    _interrupt(monkeypatch, run, calls, hold=WET_B, saved=(WET_A,))
    checkpoint = json.loads((_stage(run) / "run.json").read_bytes())
    assert checkpoint["finished"] == [ALPHA, BETA]
    (_stage(run) / "observations" / "1.json").unlink()

    _, evidence = _resume(run, calls)

    assert calls == {ROBOTS: 2, ALPHA: 2, BETA: 1, WET_A: 1, WET_B: 2}
    assert [s.requested_url for s in evidence.sources] == [ALPHA, BETA, WET_A, WET_B]


def test_sh03_refetched_page_with_new_links_replaces_stale_later_observations(
    monkeypatch, tmp_path
) -> None:
    run = tmp_path / "changed frontier"
    calls = Counter()
    _interrupt(monkeypatch, run, calls, hold=WET_B, saved=(WET_A,))
    (_stage(run) / "observations" / "1.json").write_bytes(b"")
    wet_c = f"{ORIGIN}/wetlands-c"
    pages = {
        **PAGES,
        ALPHA: PAGES[ALPHA].replace(b"wetlands-a", b"wetlands-c"),
        wet_c: b"<p>Synthetic wetland station C reading.</p>",
    }

    _, evidence = _resume(run, calls, pages)

    assert [s.requested_url for s in evidence.sources] == [ALPHA, BETA, wet_c, WET_B]
    assert calls[wet_c] == 1
    assert calls[WET_A] == 1


def test_sh03_valid_but_mismatched_observation_still_fails_closed(
    monkeypatch, tmp_path
) -> None:
    run = tmp_path / "mismatched observation"
    _interrupt(monkeypatch, run, Counter(), hold=WET_B)
    observations = _stage(run) / "observations"
    (observations / "1.json").write_bytes((observations / "2.json").read_bytes())

    with pytest.raises(ValueError, match="does not match the resumed frontier"):
        _resume(run, Counter())

    assert (observations / "1.json").is_file()
    assert not run.exists()


@pytest.mark.parametrize(
    "damage",
    [b'["alpha"]', b"null", b"\xff\xfe{"],
    ids=["array", "json-null", "not-utf8"],
)
def test_sh03_observation_that_is_not_a_json_object_is_refetched(
    monkeypatch, tmp_path, damage
) -> None:
    run = tmp_path / "non-object observation"
    calls = Counter()
    _interrupt(monkeypatch, run, calls, hold=WET_B, saved=(WET_A,))
    (_stage(run) / "observations" / "1.json").write_bytes(damage)

    _, evidence = _resume(run, calls)

    assert calls == {ROBOTS: 2, ALPHA: 2, BETA: 1, WET_A: 1, WET_B: 2}
    assert [s.requested_url for s in evidence.sources] == [ALPHA, BETA, WET_A, WET_B]


def _extra_field(record):
    record["added_by_a_newer_schema"] = True


def _missing_field(record):
    del record["source"]


@pytest.mark.parametrize(
    "change", [_extra_field, _missing_field], ids=["extra-field", "missing-field"]
)
def test_sh03_well_formed_observation_failing_the_schema_fails_closed(
    monkeypatch, tmp_path, change
) -> None:
    run = tmp_path / "other schema observation"
    calls = Counter()
    _interrupt(monkeypatch, run, calls, hold=WET_B, saved=(WET_A,))
    saved = _stage(run) / "observations" / "1.json"
    record = json.loads(saved.read_bytes())
    change(record)
    saved.write_bytes(json.dumps(record).encode())
    before = Counter(calls)
    damaged = saved.read_bytes()

    with pytest.raises(ValueError, match="Observation"):
        _resume(run, calls)

    assert saved.read_bytes() == damaged
    assert calls[ALPHA] == before[ALPHA] == 1
    assert not run.exists()


def test_sh03_resume_never_refetches_a_completed_observation(
    monkeypatch, tmp_path
) -> None:
    run = tmp_path / "counted resume"
    calls = Counter()
    _interrupt(monkeypatch, run, calls, hold=WET_B, saved=(WET_A,))
    before = Counter(calls)

    _, evidence = _resume(run, calls)

    assert before == {ROBOTS: 1, ALPHA: 1, BETA: 1, WET_A: 1, WET_B: 1}
    assert calls - before == {ROBOTS: 1, WET_B: 1}
    assert [s.id for s in evidence.sources] == ["S1", "S2", "S3", "S4"]


def _published_with_orphan(monkeypatch, tmp_path):
    from evidence_atlas import crawl

    run = tmp_path / "published run"
    # Simulate a crash after publication, before the stage is retired.
    monkeypatch.setattr(crawl, "_retire", lambda stage: stage)
    monkeypatch.setattr(crawl, "clean_stage", lambda stage: None)
    calls = Counter()
    _, evidence = _resume_fresh(run, calls)
    monkeypatch.undo()
    stage = _stage(run)
    assert (stage / "run.json").is_file()
    return run, stage, evidence, calls


def _resume_fresh(run, calls):
    from evidence_atlas import crawl

    @asynccontextmanager
    async def request(url):
        address = str(url)
        calls[address] += 1
        yield Response(404) if address == ROBOTS else Response(data=PAGES[address])

    return asyncio.run(
        crawl.collect(run, _settings([ALPHA, BETA]), mode="collect", request=request)
    )


def test_sh03_orphan_stage_of_a_published_run_is_cleaned_despite_corruption(
    monkeypatch, tmp_path
) -> None:
    run, stage, evidence, calls = _published_with_orphan(monkeypatch, tmp_path)
    (stage / "run.json.bak").write_bytes((stage / "run.json").read_bytes())
    (stage / "run.json").write_bytes(b"\0\0\0")
    before = Counter(calls)

    _, resumed = _resume(run, calls)

    assert resumed == evidence
    assert calls == before
    assert not stage.exists()


def test_sh03_locked_orphan_stage_is_left_alone(monkeypatch, tmp_path) -> None:
    from evidence_atlas.collection_state import locked

    run, stage, evidence, calls = _published_with_orphan(monkeypatch, tmp_path)

    with locked(stage):
        _, resumed = _resume(run, calls)

    assert resumed == evidence
    assert stage.is_dir()


def test_sh03_stage_of_another_collection_is_left_alone(monkeypatch, tmp_path) -> None:
    run, stage, evidence, calls = _published_with_orphan(monkeypatch, tmp_path)
    state = json.loads((stage / "run.json").read_bytes())
    state["collection_id"] = "0" * 32
    (stage / "run.json").write_bytes(json.dumps(state).encode())

    _, resumed = _resume(run, calls)

    assert resumed == evidence
    assert stage.is_dir()


# --- R1: one key for redirect lookup, aliases and reuse -----------------------


def test_r1_relative_redirect_with_encoded_colon_reuses_the_completed_page(
    monkeypatch, tmp_path
) -> None:
    from evidence_atlas import crawl

    alias = f"{ORIGIN}/dir/page"
    target = f"{ORIGIN}/dir/a:b"
    write = crawl.atomic_write
    paths = Counter()

    async def exercise():
        target_saved = asyncio.Event()

        def observe(path, data):
            write(path, data)
            if path.parent.name == "observations" and json.loads(data)["url"] == target:
                target_saved.set()

        monkeypatch.setattr(crawl, "atomic_write", observe)

        @asynccontextmanager
        async def request(url):
            # Count by decoded path so `a%3Ab` and `a:b` are the same page.
            paths[url.path] += 1
            if url.path == "/robots.txt":
                yield Response(404)
            elif url.path == "/dir/page":
                await target_saved.wait()
                yield Response(302, headers={"Location": "a%3Ab"})
            else:
                assert url.path == "/dir/a:b"
                yield Response(data=b"<p>Synthetic wetland reading.</p>")

        return await asyncio.wait_for(
            crawl.collect(
                tmp_path / "encoded colon",
                _settings([alias, target], depth=0, max_urls=2),
                mode="collect",
                request=request,
            ),
            timeout=5,
        )

    _, evidence = asyncio.run(exercise())

    assert paths == {"/robots.txt": 1, "/dir/page": 1, "/dir/a:b": 1}
    assert [
        (source.id, source.requested_url, source.final_url, source.outcome)
        for source in evidence.sources
    ] == [("S1", alias, target, "ok")]


# --- L3: a published stage is retired before its lock is released ------------


def _in_thread(function, *args):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(function, *args).result(timeout=10)


@pytest.mark.parametrize("rename", ["allowed", "refused"])
def test_l3_resume_in_the_publish_window_never_republishes(
    monkeypatch, tmp_path, rename
) -> None:
    """A resume that passed its published check early takes the lock late."""
    from evidence_atlas import crawl

    if rename == "refused":
        # Windows refuses to rename a directory that holds an open file.
        original = os.rename

        def refuse(source, target):
            if ".eatlas-retired-" in os.fspath(target):
                raise PermissionError(errno.EACCES, "Access is denied")
            original(source, target)

        monkeypatch.setattr(os, "rename", refuse)
    run = tmp_path / "publish window"
    clean = crawl.clean_stage
    check = crawl._resume_published
    raced = {}

    def stale_check(*args):
        # The racing resume looked before the manifest existed.
        monkeypatch.setattr(crawl, "_resume_published", check)

    def window(stage):
        monkeypatch.setattr(crawl, "clean_stage", clean)
        monkeypatch.setattr(crawl, "_resume_published", stale_check)
        try:
            raced["result"] = _in_thread(
                _resume, run, raced.setdefault("calls", Counter())
            )
        except (OSError, ValueError) as exc:
            raced["error"] = exc
        clean(stage)

    monkeypatch.setattr(crawl, "clean_stage", window)
    calls = Counter()
    _, evidence = _resume_fresh(run, calls)
    published = (run / "evidence.json").read_bytes()

    assert "error" not in raced, repr(raced.get("error"))
    assert raced["result"][1] == evidence
    assert raced["calls"] == {}
    assert (run / "evidence.json").read_bytes() == published
    assert not _stage(run).exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the stage path in place")
def test_l3_orphan_cleanup_never_removes_a_newer_stage(monkeypatch, tmp_path) -> None:
    """Cleanup after unlock must not hit a stage created in the window."""
    from evidence_atlas import crawl
    from evidence_atlas.collection_state import initialize

    run, stage, evidence, calls = _published_with_orphan(monkeypatch, tmp_path)
    newer = json.loads((stage / "run.json").read_bytes())
    newer["collection_id"] = "f" * 32
    clean = crawl.clean_stage

    def window(path):
        # Another process removes the orphan and stages a new collection.
        import shutil

        shutil.rmtree(stage, ignore_errors=True)
        initialize(stage, newer)
        clean(path)

    monkeypatch.setattr(crawl, "clean_stage", window)
    _, resumed = _resume(run, calls)

    assert resumed == evidence
    assert json.loads((stage / "run.json").read_bytes())["collection_id"] == "f" * 32


# --- L3: a stage abandoned before its first checkpoint ------------------------


def _abandoned_stage(run, layout):
    stage = _stage(run)
    stage.mkdir()
    if "lock" in layout:
        (stage / "lock").write_bytes(b"\0")
    if "observations" in layout:
        (stage / "observations").mkdir()
    if "partial" in layout:
        (stage / ".eatlas-partial").write_bytes(b'{"schema_version": 1, "coll')
    return stage


_ABANDONED = {
    "bare": (),
    "lock-only": ("lock",),
    "lock-and-empty-observations": ("lock", "observations"),
    "partial-first-write": ("lock", "observations", "partial"),
}


@pytest.mark.parametrize("layout", _ABANDONED.values(), ids=_ABANDONED.keys())
def test_l3_new_collect_replaces_an_abandoned_stage(tmp_path, layout) -> None:
    run = tmp_path / "abandoned run"
    _abandoned_stage(run, layout)
    calls = Counter()

    _, evidence = _resume_fresh(run, calls)

    assert [s.requested_url for s in evidence.sources] == [ALPHA, BETA, WET_A, WET_B]
    assert not _stage(run).exists()


@pytest.mark.parametrize("layout", _ABANDONED.values(), ids=_ABANDONED.keys())
def test_l3_resume_reports_and_removes_an_abandoned_stage(tmp_path, layout) -> None:
    run = tmp_path / "abandoned resume"
    _abandoned_stage(run, layout)

    with pytest.raises(ValueError, match="abandoned before its first checkpoint"):
        _resume(run, Counter())

    assert not _stage(run).exists()
    assert not run.exists()


_KEPT = {
    "observation": ("observations", "1.json"),
    "partial-observation": ("observations", ".eatlas-partial"),
    "backup-checkpoint": ("run.json.bak",),
    "raw": ("raw.bin",),
    "unknown": ("notes.txt",),
}


@pytest.mark.parametrize("entry", _KEPT.values(), ids=_KEPT.keys())
def test_l3_stage_with_any_saved_state_is_never_removed(tmp_path, entry) -> None:
    from evidence_atlas.storage import OutputExists

    run = tmp_path / "kept stage"
    stage = _abandoned_stage(run, ("lock", "observations"))
    path = stage.joinpath(*entry)
    path.write_bytes(b"{}")

    with pytest.raises(OutputExists, match="already staged"):
        _resume_fresh(run, Counter())
    with pytest.raises(ValueError):
        _resume(run, Counter())

    assert path.read_bytes() == b"{}"
    assert (stage / "lock").is_file()


def test_l3_locked_abandoned_stage_is_left_alone(tmp_path) -> None:
    from evidence_atlas.collection_state import locked
    from evidence_atlas.storage import OutputExists

    run = tmp_path / "busy stage"
    stage = _abandoned_stage(run, ("lock", "observations"))

    with locked(stage):
        with pytest.raises(OutputExists, match="already staged"):
            _resume_fresh(run, Counter())
        with pytest.raises(ValueError, match="already in progress"):
            _resume(run, Counter())

    assert (stage / "observations").is_dir()


def _newer_state():
    from evidence_atlas import crawl
    from evidence_atlas.capture import captured_at

    settings = _settings([ALPHA, BETA])
    return crawl.Checkpoint(
        collection_id="f" * 32,
        settings=settings,
        created_at=captured_at(),
        frontier=list(crawl.Crawl(settings).pending.values()),
    ).model_dump()


@pytest.mark.parametrize("path", ["free", "taken"])
def test_l3_unlocked_discard_never_removes_a_stage_created_in_the_window(
    monkeypatch, tmp_path, path
) -> None:
    """Two collects race on a stage with no lock file to serialize them."""
    import shutil

    from evidence_atlas.collection_state import initialize
    from evidence_atlas.storage import OutputExists

    run = tmp_path / "racing collects"
    stage = _abandoned_stage(run, ())
    original = os.rename
    newer = _newer_state()
    moved = []

    def race(source, target):
        if ".eatlas-retired-" in os.fspath(target) and not moved:
            # Between the check and the rename, process B stages a collection.
            shutil.rmtree(stage)
            initialize(stage, newer)
            moved.append(target)
            original(source, target)
            if path == "taken":
                # Process C stages yet another collection at the free path.
                initialize(stage, {**newer, "collection_id": "e" * 32})
            return
        original(source, target)

    monkeypatch.setattr(os, "rename", race)

    with pytest.raises(OutputExists) as raised:
        _resume_fresh(run, Counter())

    assert moved
    assert not run.exists()
    retired = moved[0]
    if path == "free":
        assert "already staged" in str(raised.value)
        saved = json.loads((stage / "run.json").read_bytes())
        assert saved["collection_id"] == "f" * 32
        assert not os.path.lexists(retired)
    else:
        assert os.fspath(retired) in str(raised.value)
        saved = json.loads((retired / "run.json").read_bytes())
        assert saved["collection_id"] == "f" * 32
        assert json.loads((stage / "run.json").read_bytes())["collection_id"] == (
            "e" * 32
        )


@pytest.mark.parametrize("layout", _ABANDONED.values(), ids=_ABANDONED.keys())
def test_l3_resume_after_publication_reports_the_pack_not_an_abandoned_stage(
    monkeypatch, tmp_path, layout
) -> None:
    """A resume in the post-publish cleanup window returns the published pack."""
    from evidence_atlas import crawl

    run = tmp_path / "cleanup window"
    _, evidence = _resume_fresh(run, Counter())
    # What a partly removed Windows stage leaves at its path.
    _abandoned_stage(run, layout)
    check = crawl._resume_published

    def stale_check(*args):
        # The resume looked for the manifest before it existed.
        monkeypatch.setattr(crawl, "_resume_published", check)

    monkeypatch.setattr(crawl, "_resume_published", stale_check)
    calls = Counter()

    _, resumed = _resume(run, calls)

    assert resumed == evidence
    assert calls == {}
    assert not _stage(run).exists()
