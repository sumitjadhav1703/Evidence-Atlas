"""Build and reopen portable evidence packs."""

import hashlib
import json
import os
import re
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .models import MAX_BYTES, MAX_SOURCES, Evidence
from .render import (
    REPORT_TEMPLATE,
    evidence_markdown,
    index_markdown,
    manifest_record,
    source_markdown,
)
from .storage import UnsafePath, atomic_write, directory_path, file_exists, replace_path

# The size of evidence.json is driven by its record count, not by its text.
# Each block, inline mark or link record is made from at least 3 input bytes
# ("a\n\n" in text, "<p>" or "<b>" in HTML), and the largest record, a table
# cell with 7-digit ids and spans, is 514 bytes of indented JSON. Text is
# stored up to three times (block, link text, title), at most 6 bytes per
# input byte (a control character becomes "\u0001"). Measured worst cases are
# about 117 bytes of JSON per input byte; this bound allows about 230.
MIN_INPUT_BYTES_PER_RECORD = 3
MAX_RECORD_JSON_BYTES = 640
MAX_TEXT_JSON_PER_INPUT_BYTE = 18
SOURCE_OVERHEAD_BYTES = 1024 * 1024
SOURCE_FILE = re.compile(r"S[1-9][0-9]{0,8}\.md")


def evidence_cap(*, max_sources: int, max_bytes: int) -> int:
    """The largest evidence.json eatlas can write for these limits.

    ``max_sources`` sources of at most ``max_bytes`` kept input bytes each.
    The bound follows the record count, so a text of many tiny paragraphs,
    which is far larger as JSON than its input, still fits.
    """
    records = max_bytes // MIN_INPUT_BYTES_PER_RECORD + 1
    per_source = (
        records * MAX_RECORD_JSON_BYTES
        + max_bytes * MAX_TEXT_JSON_PER_INPUT_BYTE
        + SOURCE_OVERHEAD_BYTES
    )
    return max_sources * per_source + SOURCE_OVERHEAD_BYTES


# About 45 GiB for 40 sources of 5 MiB. The cap does not make a large pack
# cheap to open: it refuses only files that no eatlas run could have written,
# without reading them. Writing such a pack took the same memory.
MAX_EVIDENCE_BYTES = evidence_cap(max_sources=MAX_SOURCES, max_bytes=MAX_BYTES)


class EvidenceTooLarge(ValueError):
    """evidence.json is larger than any pack eatlas writes. It is not read."""


def json_bytes(value: object, *, pretty: bool = True) -> bytes:
    if pretty:
        text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    else:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.encode("utf-8")


def _too_large(path: Path) -> EvidenceTooLarge:
    return EvidenceTooLarge(
        f"evidence.json is larger than the {MAX_EVIDENCE_BYTES:,}-byte limit, "
        f"above any pack Evidence Atlas writes, so it was not opened: {path}"
    )


def _read_capped(path: Path) -> bytes:
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > MAX_EVIDENCE_BYTES:
            raise _too_large(path)
        # Ask only for what the file holds (plus one byte to notice growth);
        # read(cap) would request a cap-sized buffer up front.
        data = stream.read(min(size, MAX_EVIDENCE_BYTES) + 1)
    if len(data) > MAX_EVIDENCE_BYTES:
        raise _too_large(path)
    if len(data) > size:
        raise ValueError(f"evidence.json changed while it was being read: {path}")
    return data


def load(run: Path) -> tuple[Path, Evidence, bytes]:
    run = directory_path(run)
    path = run / "evidence.json"
    if not file_exists(path):
        raise ValueError(f"Evidence pack has no evidence.json: {run}")
    data = _read_capped(path)
    return run, Evidence.model_validate_json(data), data


def derived_files(run: Path, evidence: Evidence) -> dict[Path, bytes]:
    """Every file rebuilt from evidence.json, with MANIFEST.json last."""
    files = {
        run / "INDEX.md": index_markdown(evidence).encode("utf-8"),
        run / "evidence.md": evidence_markdown(evidence).encode("utf-8"),
    }
    for source in evidence.sources:
        files[run / "sources" / f"{source.id}.md"] = source_markdown(source).encode(
            "utf-8"
        )
    files[run / "MANIFEST.json"] = json_bytes(
        manifest_record(evidence, version("evidence-atlas"))
    )
    return files


def stale_sources(run: Path, evidence: Evidence) -> list[Path]:
    """Rendered source files in sources/ whose source is not in the evidence."""
    folder = run / "sources"
    if not folder.is_dir():
        return []
    directory_path(folder)
    current = {f"{source.id}.md" for source in evidence.sources}
    stale = []
    for path in sorted(folder.iterdir()):
        if SOURCE_FILE.fullmatch(path.name) and path.name not in current:
            try:
                if file_exists(path):
                    stale.append(path)
            except UnsafePath:
                continue  # a link or hard link is never removed through
    return stale


def _raw_name(evidence: Evidence, raw: bytes) -> str:
    digest = hashlib.sha256(raw).hexdigest()
    matches = [source.id for source in evidence.sources if source.sha256_raw == digest]
    ids = [source.id for source in evidence.sources]
    # Older packs and sources without a raw digest keep the first source's name.
    return f"{(matches or ids or ['S1'])[0]}.bin"


def _build(
    run: Path,
    evidence: Evidence,
    *,
    canonical: bool,
    raw: bytes | None = None,
    keep_template: bool = False,
) -> None:
    derived = derived_files(run, evidence)
    manifest = run / "MANIFEST.json"
    written = {path: data for path, data in derived.items() if path != manifest}
    template = run / "REPORT_TEMPLATE.md"
    if not (keep_template and file_exists(template)):
        written[template] = REPORT_TEMPLATE.encode("utf-8")
    if canonical:
        written[run / "evidence.json"] = json_bytes(evidence.model_dump())
    if not file_exists(run / "links.json"):
        written[run / "links.json"] = json_bytes([])
    directory_path(run / "sources")
    if raw is not None:
        raw_dir = directory_path(run / "raw")
        written[raw_dir / _raw_name(evidence, raw)] = raw
    # MANIFEST.json is written last, after the stale source files are gone, so
    # a manifest newer than every other file marks a complete build.
    written[manifest] = derived[manifest]
    for path in written:
        file_exists(path)
    stale = stale_sources(run, evidence)
    for path, data in written.items():
        if path == manifest:
            for old in stale:
                old.unlink(missing_ok=True)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        atomic_write(path, data)


def create(
    run: Path | None,
    evidence: Evidence,
    *,
    raw: bytes | None = None,
    links: list[dict] | None = None,
    run_state: dict | None = None,
    staging_parent: Path | None = None,
) -> Path:
    run = directory_path(run or Path(f"run-{uuid4().hex[:12]}"), fresh=True)
    run.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory_path(run.parent)
    parent = directory_path(staging_parent) if staging_parent else run.parent
    with TemporaryDirectory(dir=parent, prefix=".eatlas-") as staging:
        staged = Path(staging) / "run"
        staged.mkdir(mode=0o700)
        if links is not None:
            atomic_write(staged / "links.json", json_bytes(links))
        if run_state is not None:
            atomic_write(staged / "run.json", json_bytes(run_state))
        _build(staged, evidence, canonical=True, raw=raw)
        directory_path(run, fresh=True)
        try:
            replace_path(staged, run)
        except OSError:
            directory_path(run, fresh=True)
            raise
    return run


def rebuild(run: Path, *, keep_template: bool = False) -> Path:
    """Rewrite the rendered files from evidence.json.

    With ``keep_template`` an existing REPORT_TEMPLATE.md is user content and
    is left as it is; only a missing one is written.
    """
    run, evidence, _ = load(run)
    _build(run, evidence, canonical=False, keep_template=keep_template)
    return run
