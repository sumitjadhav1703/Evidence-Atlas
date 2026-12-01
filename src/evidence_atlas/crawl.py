"""Collect and checkpoint a bounded seed-first crawl, then publish its pack."""

import asyncio
import errno
import json
import os
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, StringConstraints, model_validator
from yarl import URL

from .anchors import text_sha256
from .capture import CAP_DIAGNOSTICS, PARSER_VERSION, capture_source, captured_at
from .collection_state import clean_stage, initialize, locked, stage_path
from .decode import Format
from .fetch import Fetcher, FetchLimits, FetchResult, Request
from .frontier import (
    MIN_RELEVANCE,
    Scope,
    SeedScope,
    canonical,
    origin_key,
    relevance,
    target_url,
    topic_terms,
    unsuitable_page,
)
from .models import Diagnostic, Evidence, Limits, Record, Source, SourceId
from .netguard import PolicyBlocked
from .pack import create, json_bytes, load
from .storage import OutputExists, atomic_write, directory_path, file_exists

_PRESETS = ((8, 8, 0, 60), (20, 20, 3, 120), (25, 40, 5, 240))
_HTML_TYPES = {"text/html", "application/xhtml+xml"}
_POLICY_OUTCOMES = {"blocked_policy", "blocked_robots"}
SeedUrl = Annotated[
    str, StringConstraints(min_length=1, max_length=8192, pattern=r"(?i)^https?://")
]
Mode = Literal["capture", "collect"]


class Seed(Record):
    url: SeedUrl
    why: str = Field(max_length=4000)


class Settings(Record):
    mode: Mode
    seeds: list[Seed] = Field(min_length=1, max_length=25)
    topic: str = Field(max_length=4000)
    depth: int = Field(ge=0, le=2)
    max_urls: int = Field(ge=1, le=40)
    max_bytes: int = Field(ge=1, le=5_000_000)
    scope: Scope
    allow_http: bool = False
    high_recall: bool = False
    format_name: Format | None = None
    keep_raw: bool = False

    @model_validator(mode="after")
    def validate_limits(self) -> "Settings":
        seed_cap, url_cap, _, _ = _PRESETS[self.depth]
        if len(self.seeds) > seed_cap or self.max_urls > url_cap:
            raise ValueError(
                f"Depth {self.depth} permits at most {seed_cap} seeds and {url_cap} URLs"
            )
        if self.mode == "capture" and (
            len(self.seeds) != 1 or self.max_urls != 1 or self.depth != 0
        ):
            raise ValueError("URL capture requires one source at zero crawl depth")
        if self.mode == "collect" and self.keep_raw:
            raise ValueError("Raw retention is available only for direct capture")
        return self


def preset_urls(depth: int) -> int:
    return _PRESETS[depth][1]


class Candidate(Record):
    url: str
    requested_url: str
    depth: int = Field(ge=0, le=2)
    why: str
    score: float = 0
    reached_from: SourceId | None = None
    edge: int | None = Field(default=None, ge=0)


class Checkpoint(Record):
    schema_version: Literal[1] = 1
    collection_id: str
    settings: Settings
    created_at: str
    status: Literal["collecting", "complete"] = "collecting"
    finished: list[str] = Field(default_factory=list, max_length=40)
    frontier: list[Candidate] = Field(default_factory=list, max_length=225)
    wave: list[Candidate] = Field(default_factory=list, max_length=40)


class Observation(Record):
    url: str
    source: Source
    redirects: list[str] = Field(default_factory=list, max_length=5)


def _key(value: str | URL, *, allow_http: bool) -> str | None:
    # Re-parse from the string form so that `a%3Ab` and `a:b` share one key.
    try:
        return str(target_url(str(value), allow_http=allow_http))
    except PolicyBlocked:
        return None


def _fatal(exc: BaseException) -> bool:
    # Resource exhaustion ends the run; any other failure stays with its URL.
    return isinstance(exc, MemoryError) or (
        isinstance(exc, OSError) and exc.errno == errno.ENOSPC
    )


class Crawl:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.terms = topic_terms(settings.topic)
        self.sources: dict[str, Source] = {}
        self.processed: list[str] = []
        self.pending: dict[str, Candidate] = {}
        self.active_wave: set[str] = set()
        self.aliases: dict[str, str] = {}
        self.links: list[dict] = []
        self.caps: set[str] = set()
        allowed_seeds = []
        for seed in settings.seeds:
            url = _key(seed.url, allow_http=True) or seed.url
            request_key = _key(seed.url, allow_http=settings.allow_http)
            if request_key is not None:
                allowed_seeds.append(URL(request_key, encoded=True))
            self.pending.setdefault(
                url, Candidate(url=url, requested_url=seed.url, depth=0, why=seed.why)
            )
        if len(self.pending) > settings.max_urls:
            raise ValueError("--max-urls must allow every distinct seed to run")
        self.scope = SeedScope(allowed_seeds, settings.scope)

    def next_wave(self) -> list[Candidate]:
        self.active_wave.clear()
        for item in tuple(self.pending.values()):
            if item.url in self.aliases:
                self._edge(item, "duplicate", self.aliases[item.url])
                del self.pending[item.url]
        if not self.pending:
            return []
        remaining = self.settings.max_urls - len(self.processed)
        depth = min(item.depth for item in self.pending.values())
        wave = []
        for item in sorted(self.pending.values(), key=lambda queued: -queued.score):
            if remaining == 0:
                self._edge(item, "max_urls")
                self.caps.add("max_urls")
            elif item.depth == depth and len(wave) < remaining:
                wave.append(item)
            else:
                continue
            del self.pending[item.url]
        self.active_wave = {item.url for item in wave}
        return wave

    def _edge(
        self, item: Candidate, disposition: str, target: str | None = None
    ) -> None:
        if item.edge is not None:
            self.links[item.edge]["disposition"] = disposition
            self.links[item.edge]["target_source"] = target

    def observe(self, item: Candidate, record: Observation) -> None:
        self.validate_observation(item, record)
        self.processed.append(item.url)
        urls = self.observed_urls(record)
        existing = next(
            (
                self.aliases[url]
                for url in reversed(urls)
                if url in self.aliases
                and self.same_result(self.sources[self.aliases[url]], record.source)
            ),
            None,
        )
        if existing is not None:
            self._edge(item, "duplicate", existing)
            for url in urls:
                self.aliases.setdefault(url, existing)
            return
        source = record.source.model_copy(update={"id": f"S{len(self.sources) + 1}"})
        self.sources[source.id] = source
        self._edge(item, "fetched", source.id)
        self.caps.update(
            diagnostic.code
            for diagnostic in source.diagnostics
            if diagnostic.code in CAP_DIAGNOSTICS
        )
        if any(diagnostic.code == "size_capped" for diagnostic in source.diagnostics):
            self.caps.add("max_bytes")
        for url in urls:
            self.aliases.setdefault(url, source.id)
        self._follow_links(source)

    @staticmethod
    def validate_observation(item: Candidate, record: Observation) -> None:
        source = record.source
        if (
            record.url != item.url
            or source.requested_url != item.requested_url
            or source.depth != item.depth
            or source.reached_from != item.reached_from
        ):
            raise ValueError("Saved observation does not match the resumed frontier")

    def key(self, value: str | URL | None) -> str | None:
        """Return the one alias-table key used for every lookup of a page."""
        if value is None:
            return None
        return _key(value, allow_http=self.settings.allow_http)

    def same_result(
        self, known: Source | FetchResult, other: Source | FetchResult
    ) -> bool:
        if known.outcome != other.outcome:
            return False
        if known.final_url is None or other.final_url is None:
            return known.final_url == other.final_url
        return (self.key(known.final_url) or known.final_url) == (
            self.key(other.final_url) or other.final_url
        )

    def observed_urls(self, record: Observation) -> list[str]:
        urls = [record.url]
        for redirected in record.redirects:
            if key := self.key(redirected):
                urls.append(key)
        return urls

    def _follow_links(self, source: Source) -> None:
        candidates = []
        for link in source.links:
            edge = {
                "from": source.final_url or source.requested_url,
                "from_source": source.id,
                "to": link.target,
                "href": link.target,
                "anchor_text": link.text,
                "in_main_content": link.in_main_content,
                "depth": source.depth + 1,
                "score": 0.0,
                "disposition": "blocked_policy",
                "target_source": None,
            }
            index = len(self.links)
            self.links.append(edge)
            try:
                url = target_url(link.target, allow_http=self.settings.allow_http)
            except PolicyBlocked:
                continue
            edge["to"] = str(url)
            if self.settings.scope == "seeds-only":
                edge["disposition"] = "seeds_only"
            elif not self.scope.admits(url):
                edge["disposition"] = "out_of_scope"
            elif unsuitable_page(url):
                edge["disposition"] = "unsuitable"
            elif source.depth >= self.settings.depth:
                edge["disposition"] = "max_depth"
            else:
                score = relevance(link, url, source.title, self.terms)
                edge["score"] = score
                edge["disposition"] = "irrelevant"
                if score >= MIN_RELEVANCE:
                    candidates.append(
                        Candidate(
                            url=str(url),
                            requested_url=str(url),
                            depth=source.depth + 1,
                            why=link.text,
                            score=score,
                            reached_from=source.id,
                            edge=index,
                        )
                    )
        admitted = 0
        link_cap = _PRESETS[self.settings.depth][2]
        for item in sorted(candidates, key=lambda candidate: -candidate.score):
            if (
                item.url in self.aliases
                or item.url in self.pending
                or item.url in self.active_wave
            ):
                self._edge(item, "duplicate", self.aliases.get(item.url))
            elif admitted == link_cap:
                self._edge(item, "per_page_limit")
                self.caps.add("per_page_limit")
            else:
                self.pending[item.url] = item
                self._edge(item, "queued")
                admitted += 1

    def known_source(self, key: str) -> Source | None:
        source_id = self.aliases.get(key)
        return self.sources[source_id] if source_id is not None else None

    def finalize_links(self) -> list[dict]:
        for edge in self.links:
            if edge["disposition"] == "duplicate" and edge["target_source"] is None:
                edge["target_source"] = self.aliases.get(edge["to"])
        return self.links

    def observation(self, item: Candidate, result: FetchResult) -> Observation:
        metadata = {
            "source_id": "S1",
            "title": result.final_url or item.requested_url,
            "fetched_at": captured_at(),
            "requested_url": item.requested_url,
            "final_url": result.final_url,
            "http_status": result.status,
            "content_type": result.content_type,
        }
        if result.outcome in {"ok", "size_capped"}:
            format_name = self.settings.format_name or (
                "html" if result.content_type in _HTML_TYPES else "text"
            )
            source = capture_source(
                result.data,
                format_name,
                capped=result.outcome == "size_capped",
                high_recall=self.settings.high_recall,
                http_charset=result.charset,
                **metadata,
            )
        else:
            source = Source(
                id=metadata.pop("source_id"),
                parser_version=PARSER_VERSION,
                charset=result.charset,
                outcome=result.outcome,
                text_sha256=text_sha256(""),
                diagnostics=[Diagnostic(code=result.outcome, message=result.reason)],
                **metadata,
            )
        return self.observation_from_source(item, source, list(result.redirect_chain))

    @staticmethod
    def observation_from_source(
        item: Candidate,
        source: Source,
        redirects: list[str],
    ) -> Observation:
        return Observation(
            url=item.url,
            source=source.model_copy(
                update={
                    "requested_url": item.requested_url,
                    "depth": item.depth,
                    "reached_from": item.reached_from,
                    "why": item.why,
                    "relevance_score": item.score,
                }
            ),
            redirects=redirects,
        )

    def failed_observation(self, item: Candidate, exc: Exception) -> Observation:
        # A failure is never a success: it keeps no text, links or blocks.
        # A policy refusal stays a policy outcome.
        outcome = (
            "blocked_policy" if isinstance(exc, PolicyBlocked) else "network_error"
        )
        source = Source(
            id="S1",
            title=item.requested_url,
            fetched_at=captured_at(),
            requested_url=item.requested_url,
            parser_version=PARSER_VERSION,
            outcome=outcome,
            text_sha256=text_sha256(""),
            diagnostics=[
                Diagnostic(
                    code="capture_exception",
                    message=f"Capture failed unexpectedly ({type(exc).__name__})",
                )
            ],
        )
        return self.observation_from_source(item, source, [])

    def evidence(self, stamp: str) -> Evidence:
        return Evidence(
            topic=self.settings.topic,
            created_at=stamp,
            limits=Limits(
                depth=self.settings.depth,
                max_urls=self.settings.max_urls,
                max_bytes=self.settings.max_bytes,
                caps_applied=sorted(self.caps),
            ),
            sources=list(self.sources.values()),
        )


def _checkpoint(
    crawl: Crawl,
    checkpoint: Checkpoint,
    stage: Path,
    wave: list[Candidate],
) -> None:
    checkpoint.finished = list(crawl.processed)
    checkpoint.frontier = list(crawl.pending.values())
    checkpoint.wave = wave
    path = stage / "run.json"
    # Keep the last valid generation so a damaged run.json stays resumable.
    # Every generation is consistent: resume replays from the observations.
    if file_exists(path):
        previous = path.read_bytes()
        try:
            Checkpoint.model_validate_json(previous)
        except ValueError:
            pass
        else:
            atomic_write(_backup(path), previous)
    atomic_write(path, json_bytes(checkpoint.model_dump()))


def _backup(path: Path) -> Path:
    return path.with_name(f"{path.name}.bak")


def _read_checkpoint(path: Path, *, backup: bool = False) -> Checkpoint:
    """Read a checkpoint; with ``backup``, fall back to and restore its backup."""
    failure: ValueError | None = None
    for candidate in (path, _backup(path)) if backup else (path,):
        # Containment errors (symlinks, hardlinks) propagate and are never repaired.
        if not file_exists(candidate):
            continue
        data = candidate.read_bytes()
        try:
            checkpoint = Checkpoint.model_validate_json(data)
        except ValueError as exc:
            failure = failure or exc
            continue
        if candidate != path:
            atomic_write(path, data)
        return checkpoint
    if failure is not None:
        raise failure
    raise ValueError(f"No resumable collection state was found at {path.parent}")


def _retire(stage: Path) -> Path:
    """Take a locked stage out of service; return the path to remove after unlock.

    Call this while holding the stage lock. Afterwards no process can resume
    the stage, and removing the returned path cannot touch a newer stage.
    """
    retired = stage.with_name(f".eatlas-retired-{uuid4().hex}")
    try:
        os.rename(stage, retired)
    except OSError:
        # Windows refuses to rename a directory that holds the open lock.
        # Without its checkpoints the stage is no longer resumable.
        for name in ("run.json.bak", "run.json"):
            (stage / name).unlink(missing_ok=True)
        return stage
    return retired


def _abandoned(stage: Path) -> bool:
    """Return whether a stage crashed before it saved any state.

    Only a lock file, an empty observations directory and partial
    top-level writes may be present.
    """
    with os.scandir(stage) as entries:
        for entry in entries:
            if entry.is_symlink():
                return False
            if entry.is_file() and (
                entry.name == "lock" or entry.name.startswith(".eatlas-")
            ):
                continue
            if entry.name == "observations" and entry.is_dir():
                with os.scandir(entry.path) as saved:
                    if next(saved, None) is None:
                        continue
            return False
    return True


def _discard_abandoned(stage: Path) -> bool:
    """Remove a stage that holds no checkpoint and no observation."""
    directory_path(stage)
    if file_exists(stage / "lock"):
        with locked(stage):
            if not _abandoned(stage):
                return False
            removable = _retire(stage)
    else:
        # Nothing serializes the check and the rename, so another process may
        # have staged a collection at this path in between. Check the moved
        # directory again: no writer addresses it under its new name.
        if not _abandoned(stage):
            return False
        removable = stage.with_name(f".eatlas-retired-{uuid4().hex}")
        os.rename(stage, removable)
        if not _abandoned(removable):
            if os.path.lexists(stage):
                raise OutputExists(
                    f"A collection staged at {stage} while an abandoned stage "
                    f"was being removed was kept at {removable}"
                )
            os.rename(removable, stage)
            return False
    clean_stage(removable)
    return True


def _resume_published(run: Path, stage: Path, mode: Mode) -> Evidence | None:
    manifest = run / "MANIFEST.json"
    if not file_exists(manifest):
        directory_path(run, fresh=True)
        return None
    published = _read_checkpoint(run / "run.json")
    if published.status != "complete" or published.settings.mode != mode:
        raise ValueError(
            f"Resume requires a completed {mode} run or its staging directory"
        )
    _, evidence, _ = load(run)
    try:
        # Remove a leftover stage only when it provably belongs to this
        # published collection and no other process holds its lock.
        directory_path(stage)
        state = stage / "run.json"
        if file_exists(state) or file_exists(_backup(state)):
            with locked(stage):
                staged = _read_checkpoint(state, backup=True)
                if staged.collection_id != published.collection_id:
                    return evidence
                removable = _retire(stage)
            clean_stage(removable)
    except (OSError, ValueError):
        pass
    return evidence


def _origin_for(item: Candidate) -> tuple[str, str, int | None] | None:
    try:
        return origin_key(URL(item.url, encoded=True))
    except ValueError:
        return None


async def _fetch_wave(
    crawl: Crawl,
    fetcher: Fetcher,
    stage: Path,
    wave: list[Candidate],
    paths: list[Path],
    records: list[Observation | None],
) -> None:
    missing = [index for index, record in enumerate(records) if record is None]
    if not missing:
        return
    parsed_by_url: dict[str, Source] = {}
    for record in records:
        if record is not None:
            for key in crawl.observed_urls(record):
                parsed_by_url.setdefault(key, record.source)
    parse_workers = asyncio.Semaphore(2)
    page_scope = None
    if crawl.settings.mode == "collect":
        page_scope = (
            crawl.scope.admits_followed if wave[0].depth else crawl.scope.admits
        )

    def known(key: str | None) -> Source | None:
        if key is None:
            return None
        return crawl.known_source(key) or parsed_by_url.get(key)

    def redirect_lookup(url: URL) -> FetchResult | None:
        source = known(crawl.key(url))
        if source is None:
            return None
        return FetchResult(
            source.outcome,
            str(url),
            source.final_url,
            source.http_status,
            source.content_type,
            source.charset,
        )

    async def capture(item: Candidate) -> tuple[Observation, bytes | None]:
        source = known(item.url)
        if source is not None and (
            page_scope is None
            or source.final_url is None
            or page_scope(URL(source.final_url))
        ):
            aliases = (
                [source.final_url]
                if source.final_url and source.final_url != item.url
                else []
            )
            return crawl.observation_from_source(item, source, aliases), None
        result = await fetcher.fetch(
            item.url,
            page_scope=page_scope,
            redirect_lookup=redirect_lookup,
        )
        aliases = list(result.redirect_chain)
        reused = known(crawl.key(aliases[-1]) if aliases else item.url)
        if reused is not None and crawl.same_result(reused, result):
            record = crawl.observation_from_source(item, reused, aliases)
        else:
            async with parse_workers:
                record = await asyncio.to_thread(crawl.observation, item, result)
        return record, result.data if crawl.settings.keep_raw else None

    async def save(index: int) -> None:
        item = wave[index]
        raw = None
        try:
            record, raw = await capture(item)
        except Exception as exc:
            # Cancellation and KeyboardInterrupt are not Exceptions and abort.
            if _fatal(exc):
                raise
            record = crawl.failed_observation(item, exc)
        # Storage failures (containment, disk) still abort the wave.
        if raw is not None:
            atomic_write(stage / "raw.bin", raw)
        # Observation files are private staging state, read back only by
        # Observation.model_validate_json, so they use the compact serializer
        # (older indented files still load). Published files are unchanged.
        atomic_write(paths[index], record.model_dump_json().encode("utf-8"))
        records[index] = record
        for key in crawl.observed_urls(record):
            parsed_by_url.setdefault(key, record.source)

    origins = {index: _origin_for(wave[index]) for index in missing}
    active: dict[asyncio.Task[None], tuple[str, str, int | None] | None] = {}
    origin_counts: Counter[tuple[str, str, int | None] | None] = Counter()
    try:
        while missing or active:
            # Keep body memory bounded through parsing and disk publication.
            # A busy origin never occupies another origin's dispatch slots.
            for index in tuple(missing):
                if len(active) == fetcher.limits.max_requests:
                    break
                origin = origins[index]
                if origin_counts[origin] >= fetcher.limits.per_origin:
                    continue
                missing.remove(index)
                origin_counts[origin] += 1
                active[asyncio.create_task(save(index))] = origin
            completed, _ = await asyncio.wait(
                active, return_when=asyncio.FIRST_COMPLETED
            )
            for task in completed:
                origin_counts[active.pop(task)] -= 1
                task.result()
    finally:
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)


def _saved_observation(path: Path) -> Observation | None:
    # Containment errors propagate. A damaged record (empty, truncated or
    # not a JSON object) is removed so that its page is fetched again. A
    # well-formed object that fails the schema, such as a record from
    # another schema version, is kept and fails closed.
    if not file_exists(path):
        return None
    data = path.read_bytes()
    try:
        damaged = not isinstance(json.loads(data), dict)
    except ValueError:
        damaged = True
    if damaged:
        path.unlink()
        return None
    return Observation.model_validate_json(data)


async def _process_waves(
    crawl: Crawl,
    checkpoint: Checkpoint,
    stage: Path,
    fetcher: Fetcher,
) -> None:
    observations = directory_path(stage / "observations")
    saved_finished = list(checkpoint.finished)
    saved_wave = list(checkpoint.wave)
    repaired = False
    while wave := crawl.next_wave():
        # Reservation order assigns stable IDs. Observation files may appear
        # in any order and are reused even before the checkpoint is updated.
        start = len(crawl.processed)
        end = start + len(wave)
        paths = [observations / f"{index + 1}.json" for index in range(start, end)]
        records: list[Observation | None] = []
        for item, path in zip(wave, paths, strict=True):
            record = _saved_observation(path)
            if record is not None:
                try:
                    crawl.validate_observation(item, record)
                except ValueError:
                    # A valid file is discarded only when an earlier repair
                    # changed the frontier past the last checkpoint.
                    if not repaired or start + len(records) < len(saved_finished):
                        raise
                    path.unlink()
                    record = None
            records.append(record)
        gap = start + records.index(None) if None in records else end
        if gap < len(saved_finished):
            # Keep the longest valid prefix and fetch the damaged tail again.
            # Valid files after the gap are still reused.
            saved_finished = saved_finished[:gap]
            saved_wave = []
            repaired = True
        if [item.url for item in wave][: max(len(saved_finished) - start, 0)] != (
            saved_finished[start:end]
        ):
            raise ValueError("Collection staging is missing a completed observation")
        if end > len(saved_finished):
            if start == len(saved_finished) and saved_wave and wave != saved_wave:
                raise ValueError(
                    "Saved collection wave does not match the resumed frontier"
                )
            _checkpoint(crawl, checkpoint, stage, wave)
            await _fetch_wave(crawl, fetcher, stage, wave, paths, records)
        for item, record in zip(wave, records, strict=True):
            assert record is not None
            crawl.observe(item, record)
        if end >= len(saved_finished):
            _checkpoint(crawl, checkpoint, stage, [])
    if saved_finished != crawl.processed[: len(saved_finished)]:
        raise ValueError("Collection staging is missing a completed observation")


async def collect(
    run: Path,
    settings: Settings | None,
    *,
    mode: Mode,
    request: Request | None = None,
) -> tuple[Path, Evidence]:
    run = directory_path(run, fresh=settings is not None)
    stage = stage_path(run)
    if settings is not None:
        # Validate the initial frontier before claiming an output path.
        crawl = Crawl(settings)
        checkpoint = Checkpoint(
            collection_id=uuid4().hex,
            settings=settings,
            created_at=captured_at(),
            frontier=list(crawl.pending.values()),
        )
        _stage_new(run, stage, checkpoint)
    elif (published := _resume_published(run, stage, mode)) is not None:
        return run, published
    else:
        _refuse_abandoned(run, stage)
    published_meanwhile = False
    with ExitStack() as held:
        try:
            held.enter_context(locked(stage))
        except ValueError:
            # Another process published the run and retired its stage.
            if settings is not None or not file_exists(run / "MANIFEST.json"):
                raise
            published_meanwhile = True
        else:
            # The lock was free only after another process published the run.
            published_meanwhile = settings is None and file_exists(
                run / "MANIFEST.json"
            )
        if not published_meanwhile:
            evidence = await _publish_stage(run, stage, mode, request)
            removable = _retire(stage)
    if published_meanwhile:
        published = _resume_published(run, stage, mode)
        assert published is not None
        return run, published
    clean_stage(removable)
    return run, evidence


def _stage_new(run: Path, stage: Path, checkpoint: Checkpoint) -> None:
    message = f"A collection is already staged for {run}"
    try:
        initialize(stage, checkpoint.model_dump())
        return
    except OutputExists as exc:
        # A crash before the first checkpoint leaves a stage with no state.
        try:
            discarded = _discard_abandoned(stage)
        except OutputExists:
            # Report where a racing collection's stage was kept.
            raise
        except (OSError, ValueError):
            discarded = False
        if not discarded:
            raise OutputExists(message) from exc
    try:
        initialize(stage, checkpoint.model_dump())
    except OutputExists as exc:
        raise OutputExists(message) from exc


def _refuse_abandoned(run: Path, stage: Path) -> None:
    state = stage / "run.json"
    if (
        os.path.lexists(stage)
        and not os.path.lexists(state)
        and not os.path.lexists(_backup(state))
        and _discard_abandoned(stage)
    ):
        if file_exists(run / "MANIFEST.json"):
            # The run was published after the caller's manifest check, and
            # this was its partly removed stage. The caller's lock attempt
            # then finds the stage gone and returns the published pack.
            return
        raise ValueError(
            f"The collection staged at {stage} was abandoned before its first "
            "checkpoint and has been removed. Start a new collection."
        )


async def _publish_stage(
    run: Path, stage: Path, mode: Mode, request: Request | None
) -> Evidence:
    """Finish and publish a stage whose lock the caller holds."""
    checkpoint = _read_checkpoint(stage / "run.json", backup=True)
    settings = checkpoint.settings
    if settings.mode != mode:
        raise ValueError(f"This run must be resumed with {settings.mode} --resume")
    crawl = Crawl(settings)
    limits = FetchLimits(
        deadline_seconds=_PRESETS[settings.depth][3],
        max_bytes=settings.max_bytes,
    )
    async with Fetcher(
        allow_http=settings.allow_http,
        limits=limits,
        request=request,
        share_page_replies=True,
        canonicalize_page=canonical,
    ) as fetcher:
        await _process_waves(crawl, checkpoint, stage, fetcher)
    raw_path = stage / "raw.bin"
    evidence = crawl.evidence(checkpoint.created_at)
    checkpoint.status = "complete"
    _checkpoint(crawl, checkpoint, stage, [])
    raw = raw_path.read_bytes() if settings.keep_raw and file_exists(raw_path) else None
    create(
        run,
        evidence,
        raw=raw,
        links=crawl.finalize_links(),
        run_state=checkpoint.model_dump(),
        staging_parent=stage,
    )
    return evidence


def exit_status(evidence: Evidence) -> int:
    outcomes = {source.outcome for source in evidence.sources}
    if outcomes == {"ok"}:
        return 0
    if outcomes and outcomes <= _POLICY_OUTCOMES:
        return 6
    return 3
