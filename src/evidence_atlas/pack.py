"""Build and reopen portable evidence packs."""

import json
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
from .storage import atomic_write, directory_path, file_exists, replace_path


def json_bytes(value: object, *, pretty: bool = True) -> bytes:
    if pretty:
        text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    else:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.encode("utf-8")


def load(run: Path) -> tuple[Path, Evidence, bytes]:
    run = directory_path(run)
    path = run / "evidence.json"
    if not file_exists(path):
        raise ValueError(f"Evidence pack has no evidence.json: {run}")
    data = path.read_bytes()
    return run, Evidence.model_validate_json(data), data


def _build(
    run: Path, evidence: Evidence, *, canonical: bool, raw: bytes | None = None
) -> None:
    written = {
        run / "MANIFEST.json": json_bytes(
            manifest_record(evidence, version("evidence-atlas"))
        ),
        run / "INDEX.md": index_markdown(evidence).encode("utf-8"),
        run / "evidence.md": evidence_markdown(evidence).encode("utf-8"),
        run / "REPORT_TEMPLATE.md": REPORT_TEMPLATE.encode("utf-8"),
    }
    if canonical:
        written[run / "evidence.json"] = json_bytes(evidence.model_dump())
    if not file_exists(run / "links.json"):
        written[run / "links.json"] = json_bytes([])
    sources = directory_path(run / "sources")
    for source in evidence.sources:
        written[sources / f"{source.id}.md"] = source_markdown(source).encode("utf-8")
    if raw is not None:
        raw_dir = directory_path(run / "raw")
        written[raw_dir / "S1.bin"] = raw
    for path in written:
        file_exists(path)
    for path, data in written.items():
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
    with TemporaryDirectory(
        dir=staging_parent or run.parent, prefix=".eatlas-"
    ) as staging:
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
