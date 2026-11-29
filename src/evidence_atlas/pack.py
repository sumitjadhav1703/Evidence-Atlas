"""Build and reopen portable evidence packs."""

import hashlib
import json
import re
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .models import Evidence
from .render import (
    REPORT_TEMPLATE,
    evidence_markdown,
    index_markdown,
    manifest_record,
    source_markdown,
)
from .storage import UnsafePath, atomic_write, directory_path, file_exists, replace_path

# Above every pack eatlas writes: at most 40 sources of at most 5 MiB of kept
# text each, plus JSON overhead. A larger file is refused before parsing.
MAX_EVIDENCE_BYTES = 256 * 1024 * 1024
SOURCE_FILE = re.compile(r"S[1-9][0-9]{0,8}\.md")


def json_bytes(value: object, *, pretty: bool = True) -> bytes:
    if pretty:
        text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    else:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.encode("utf-8")


def _read_capped(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(MAX_EVIDENCE_BYTES + 1)
    if len(data) > MAX_EVIDENCE_BYTES:
        raise ValueError(
            f"evidence.json is larger than the {MAX_EVIDENCE_BYTES // (1024 * 1024)} MiB "
            f"limit: {path}"
        )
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
    run: Path, evidence: Evidence, *, canonical: bool, raw: bytes | None = None
) -> None:
    derived = derived_files(run, evidence)
    manifest = run / "MANIFEST.json"
    written = {path: data for path, data in derived.items() if path != manifest}
    written[run / "REPORT_TEMPLATE.md"] = REPORT_TEMPLATE.encode("utf-8")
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


def rebuild(run: Path) -> Path:
    run, evidence, _ = load(run)
    _build(run, evidence, canonical=False)
    return run
