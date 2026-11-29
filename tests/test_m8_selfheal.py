"""Self-healing doctor, packs and storage (audit H11, H13, M12, M13, M14, M21, L3, 8.B.8, 8.B.10, 8.B.11)."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import stat
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from _tools import load_tool
from test_m3_acceptance import (  # noqa: F401
    VERSION,
    cli,
    installed_paths,
    profile,
    typed_error,
)

from evidence_atlas import collection_state, pack, storage
from evidence_atlas import uninstall as uninstall_module
from evidence_atlas.capture import capture_source
from evidence_atlas.errors import filesystem_problem
from evidence_atlas.models import Evidence

STAMP = "2026-11-01T13:00:00Z"
POSIX = os.name != "nt"
OLD = time.time() - 3 * 24 * 3600
SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def managed() -> dict[str, Path]:
    from evidence_atlas.setup import Profile

    return {key: Path(value) for key, value in Profile.current().paths().items()}


def doctor(*args: str) -> dict:
    """Run doctor whatever its exit code; 0 means ok and 5 needs attention."""
    from click.testing import CliRunner

    from evidence_atlas.cli import main

    result = CliRunner().invoke(main, ["doctor", *args, "--json"])
    assert result.exit_code in (0, 5), (result.output, result.exception)
    return json.loads(result.stdout or result.stderr)


CHECKPOINT = {
    "schema_version": 1,
    "collection_id": "c" * 32,
    "settings": {
        "mode": "collect",
        "seeds": [{"url": "https://example.com/", "why": "station log"}],
        "topic": "wetlands",
        "depth": 0,
        "max_urls": 1,
        "max_bytes": 1000,
        "scope": "seeds-only",
    },
    "created_at": STAMP,
}


def checks(result: dict, code: str) -> list[dict]:
    return [check for check in result["checks"] if check["code"] == code]


def capture_run(text: str = "Wetland counts were recorded at dawn.\n") -> Path:
    return Path(cli("capture", "-", stdin=text)["run"])


def snapshot(root: Path) -> dict[str, bytes | None]:
    return {
        path.relative_to(root).as_posix(): (
            path.read_bytes() if path.is_file() and not path.is_symlink() else None
        )
        for path in sorted(root.rglob("*"))
    }


def quarantined_bytes(quarantine: Path) -> set[bytes]:
    return {path.read_bytes() for path in quarantine.rglob("*") if path.is_file()}


def age(path: Path, when: float = OLD) -> None:
    for item in [path, *(path.rglob("*") if path.is_dir() else [])]:
        if os.utime in os.supports_follow_symlinks:
            os.utime(item, (when, when), follow_symlinks=False)
        elif not item.is_symlink():  # Windows: utime cannot skip links
            os.utime(item, (when, when))


def sample_source(source_id: str = "S1", **update) -> dict:
    html = (
        b"<h1>Station log</h1><p>Counts were recorded.</p>"
        b"<ul><li>Heron</li></ul><table><tr><td>Cell</td></tr></table>"
    )
    source = capture_source(
        html, "html", source_id=source_id, title="Log", fetched_at=STAMP
    )
    return {**source.model_dump(), **update}


def sample_evidence(*sources: dict, **update) -> dict:
    sources = sources or (sample_source(),)
    return {
        "created_at": STAMP,
        "limits": {"max_urls": max(1, len(sources))},
        "sources": list(sources),
        **update,
    }


def validate(data: dict) -> Evidence:
    return Evidence.model_validate_json(json.dumps(data))


# --- H13 and SH-02: manifest dead-end and reconstruction --------------------


def add_manifest_keys(manifest: Path, keys: dict[str, str]) -> bytes:
    data = json.loads(manifest.read_bytes())
    for key, digest in keys.items():
        data["files"][key] = {"sha256": digest, "created": True}
    raw = json.dumps(data).encode()
    manifest.write_bytes(raw)
    return raw


def test_h13_uninstall_keeps_files_of_unknown_manifest_keys(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed()
    stale = home / ".claude" / "skills" / "evidence-atlas" / "renamed.md"
    stale.write_bytes(b"left by an older release\n")
    add_manifest_keys(
        owned["manifest"],
        {".claude/skills/evidence-atlas/renamed.md": "0" * 64},
    )
    result = cli("uninstall", "--yes")
    assert result["status"] == "uninstalled"
    assert stale.read_bytes() == b"left by an older release\n"
    kept = {Path(entry["path"]): entry["reason"] for entry in result["keep"]}
    assert kept[stale] == uninstall_module.FOREIGN
    for path in installed_paths(home):
        assert not path.exists()


def test_h13_doctor_fix_prunes_unknown_keys_and_repairs_version_skew(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed()
    present = home / ".claude" / "skills" / "evidence-atlas" / "renamed.md"
    present.write_bytes(b"still here\n")
    data = json.loads(owned["manifest"].read_bytes())
    tracked = set(data["files"])
    data["tool_version"] = "0.0.0"
    owned["manifest"].write_bytes(json.dumps(data).encode())
    before = add_manifest_keys(
        owned["manifest"],
        {
            ".claude/skills/evidence-atlas/renamed.md": "1" * 64,
            ".claude/skills/evidence-atlas/gone.md": "2" * 64,
        },
    )
    report = cli("doctor", expected=5)
    problems = checks(report, "ENV_STATE_CORRUPT")
    assert problems
    assert all(c["next_action"] == "Run eatlas doctor --fix." for c in problems)
    repaired = cli("doctor", "--fix")
    assert repaired["status"] == "ok", repaired
    [fixed] = checks(repaired, "ENV_STATE_CORRUPT")
    assert fixed["status"] == "fixed"
    assert checks(repaired, "SKILL_VERSION_SKEW")[0]["status"] == "fixed"
    manifest = json.loads(owned["manifest"].read_bytes())
    assert manifest["tool_version"] == VERSION
    assert not any(key.endswith(("renamed.md", "gone.md")) for key in manifest["files"])
    assert set(manifest["files"]) == tracked
    assert before in quarantined_bytes(owned["quarantine"])
    assert present.read_bytes() == b"still here\n"
    assert cli("doctor")["status"] == "ok"
    assert cli("uninstall", "--yes")["status"] == "uninstalled"
    assert present.read_bytes() == b"still here\n"


def test_sh02_corrupt_manifest_is_rebuilt_from_bundle_files_then_uninstall_works(
    profile,  # noqa: F811
):
    home, _ = profile
    cli("setup", "--yes")
    owned = managed()
    tracked = set(json.loads(owned["manifest"].read_bytes())["files"])
    corrupt = b"{ deliberately invalid manifest"
    owned["manifest"].write_bytes(corrupt)
    typed_error(cli("uninstall", "--yes", expected=5), "ENV_STATE_CORRUPT")
    repaired = cli("doctor", "--fix")
    assert repaired["status"] == "ok", repaired
    [fixed] = checks(repaired, "ENV_STATE_CORRUPT")
    assert fixed["status"] == "fixed"
    manifest = json.loads(owned["manifest"].read_bytes())
    assert manifest["tool_version"] == VERSION
    assert set(manifest["files"]) == tracked
    for key, ownership in manifest["files"].items():
        digest = hashlib.sha256((home / key).read_bytes()).hexdigest()
        assert ownership == {"sha256": digest, "created": False}
    assert corrupt in quarantined_bytes(owned["quarantine"])
    result = cli("uninstall", "--yes")
    assert result["status"] == "uninstalled"
    kept = {Path(entry["path"]): entry["reason"] for entry in result["keep"]}
    for path in installed_paths(home):
        assert kept[path] == uninstall_module.PREEXISTING


def test_sh02_reconstruction_keeps_created_flags_whose_hash_still_matches(
    profile,  # noqa: F811
):
    home, _ = profile
    cli("setup", "--yes")
    owned = managed()
    data = json.loads(owned["manifest"].read_bytes())
    data["tool_version"] = ""
    owned["manifest"].write_bytes(json.dumps(data).encode())
    assert cli("doctor", "--fix")["status"] == "ok"
    manifest = json.loads(owned["manifest"].read_bytes())
    assert all(item["created"] for item in manifest["files"].values())
    cli("uninstall", "--yes")
    for path in installed_paths(home):
        assert not path.exists()


def test_sh02_reconstruction_never_claims_an_edited_skill(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed()
    edited = installed_paths(home)[0]
    edited.write_bytes(b"my own notes\n")
    owned["manifest"].write_bytes(b"not json")
    cli("doctor", "--fix")
    manifest = json.loads(owned["manifest"].read_bytes())
    assert edited.relative_to(home).as_posix() not in manifest["files"]
    assert edited.read_bytes() == b"my own notes\n"
    cli("uninstall", "--yes")
    assert edited.read_bytes() == b"my own notes\n"


# --- SH-04 and M21: derived drift, schema versions, links -------------------


def test_sh04_derived_drift_is_rebuilt_and_never_quarantined(profile):  # noqa: F811
    cli("setup", "--yes")
    run = capture_run()
    quarantine = managed()["quarantine"]
    canonical = (run / "evidence.json").read_bytes()
    derived = {
        name: (run / name).read_bytes()
        for name in ("MANIFEST.json", "INDEX.md", "evidence.md", "sources/S1.md")
    }
    (run / "INDEX.md").unlink()
    (run / "MANIFEST.json").unlink()
    (run / "evidence.md").write_bytes(b"stale rendering\n")
    (run / "sources" / "S1.md").write_bytes(b"[S1#B1] truncated")
    (run / "sources" / "S9.md").write_bytes(b"[S9#B1] from an older capture")
    (run / "sources" / "notes.txt").write_bytes(b"user notes\n")
    damaged = snapshot(run)
    report = cli("doctor", expected=5)
    [problem] = checks(report, "RUN_DERIVED_DRIFT")
    assert problem["status"] == "problem" and problem["path"] == str(run)
    assert snapshot(run) == damaged
    repaired = cli("doctor", "--fix")
    assert repaired["status"] == "ok", repaired
    [fixed] = checks(repaired, "RUN_DERIVED_DRIFT")
    assert fixed["status"] == "fixed"
    assert run.is_dir()
    assert (run / "evidence.json").read_bytes() == canonical
    assert {name: (run / name).read_bytes() for name in derived} == derived
    assert not (run / "sources" / "S9.md").exists()
    assert (run / "sources" / "notes.txt").read_bytes() == b"user notes\n"
    saved = quarantined_bytes(quarantine)
    assert {
        b"stale rendering\n",
        b"[S1#B1] truncated",
        b"[S9#B1] from an older capture",
    } <= saved
    assert cli("doctor")["status"] == "ok"


def test_sh04_canonical_corruption_is_still_quarantined(profile):  # noqa: F811
    cli("setup", "--yes")
    run = capture_run()
    (run / "evidence.json").write_bytes(b'{"schema_version": 1, "sources": "x"}')
    repaired = cli("doctor", "--fix")
    assert checks(repaired, "ENV_STATE_CORRUPT")[0]["status"] == "fixed"
    assert not run.exists()


def test_m21_future_manifest_schema_is_reported_and_left_in_place(profile):  # noqa: F811
    cli("setup", "--yes")
    run = capture_run()
    manifest = json.loads((run / "MANIFEST.json").read_bytes())
    manifest["schema_version"] = 2
    (run / "MANIFEST.json").write_bytes(json.dumps(manifest).encode())
    before = snapshot(run)
    for args in (("doctor",), ("doctor", "--fix")):
        result = cli(*args, expected=5)
        [problem] = checks(result, "SCHEMA_VERSION_MISMATCH")
        assert problem["status"] == "problem" and problem["path"] == str(run)
        assert snapshot(run) == before


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_m21_a_linked_run_entry_is_reported_as_unsafe_and_never_moved(
    profile,  # noqa: F811
    tmp_path,
):
    cli("setup", "--yes")
    runs = managed()["runs"]
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "run.json").write_bytes(b"not a checkpoint")
    link = runs / "linked"
    link.symlink_to(outside, target_is_directory=True)
    for args in (("doctor",), ("doctor", "--fix")):
        result = cli(*args, expected=5)
        [problem] = checks(result, "UNSAFE_PATH")
        assert problem["path"] == str(link)
        assert link.is_symlink() and (outside / "run.json").is_file()


@pytest.mark.skipif(os.name != "nt", reason="NTFS junctions exist only on Windows")
def test_m21_a_junction_in_runs_is_reported_as_unsafe_and_never_moved(
    profile,  # noqa: F811
    tmp_path,
):
    import _winapi

    cli("setup", "--yes")
    runs = managed()["runs"]
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "run.json").write_bytes(b"not a checkpoint")
    junction = runs / "junction"
    _winapi.CreateJunction(str(outside), str(junction))
    result = cli("doctor", "--fix", expected=5)
    [problem] = checks(result, "UNSAFE_PATH")
    assert problem["path"] == str(junction)
    assert junction.exists() and (outside / "run.json").is_file()


# --- H11: staging parent, parent fsync, replace window ----------------------


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_h11_create_refuses_a_linked_staging_parent(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "staging"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        pack.create(tmp_path / "run", validate(sample_evidence()), staging_parent=link)
    assert not (tmp_path / "run").exists()
    assert list(outside.iterdir()) == []


@pytest.mark.skipif(not POSIX, reason="directory fsync is POSIX-only")
def test_h11_atomic_write_fsyncs_the_parent_directory(tmp_path, monkeypatch):
    synced = []
    real = os.fsync

    def record(fd):
        synced.append(stat.S_ISDIR(os.fstat(fd).st_mode))
        return real(fd)

    monkeypatch.setattr(os, "fsync", record)
    storage.atomic_write(tmp_path / "file.txt", b"data")
    assert (tmp_path / "file.txt").read_bytes() == b"data"
    assert synced[-1] is True, synced


@pytest.mark.skipif(not POSIX, reason="directory fsync is POSIX-only")
@pytest.mark.parametrize("code", [errno.EINVAL, errno.ENOTSUP, errno.EBADF])
def test_h11_unsupported_directory_fsync_is_ignored(tmp_path, monkeypatch, code):
    real = os.fsync

    def fail_on_directories(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(code, os.strerror(code))
        return real(fd)

    monkeypatch.setattr(os, "fsync", fail_on_directories)
    storage.atomic_write(tmp_path / "file.txt", b"data")
    assert (tmp_path / "file.txt").read_bytes() == b"data"


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_h11_a_parent_swapped_after_the_check_never_receives_the_write(
    tmp_path, monkeypatch
):
    parent = tmp_path / "parent"
    parent.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    moved = tmp_path / "moved"
    real = storage.file_exists
    calls = {"n": 0}

    def swap_on_last_check(path, **kwargs):
        result = real(path, **kwargs)
        calls["n"] += 1
        if calls["n"] == 2:
            parent.rename(moved)
            parent.symlink_to(outside, target_is_directory=True)
        return result

    monkeypatch.setattr(storage, "file_exists", swap_on_last_check)
    try:
        storage.atomic_write(parent / "target.txt", b"data")
    except OSError:
        pass
    assert list(outside.iterdir()) == []


# --- M12: bounded load, raw name, rebuild pruning and order -----------------


def test_m12_load_refuses_an_oversized_evidence_file(tmp_path, monkeypatch):
    run = pack.create(tmp_path / "run", validate(sample_evidence()))
    monkeypatch.setattr(pack, "MAX_EVIDENCE_BYTES", 512, raising=False)
    with pytest.raises(ValueError, match="evidence.json is larger than"):
        pack.load(run)


def test_m12_evidence_read_cap_is_bounded():
    # Finite, and derived from the model limits (see the review tests below).
    assert 0 < pack.MAX_EVIDENCE_BYTES < 1024**4


def test_m12_raw_bytes_are_named_after_the_source_id(tmp_path):
    raw = b"raw page bytes"
    source = sample_source("S2", sha256_raw=hashlib.sha256(raw).hexdigest())
    run = pack.create(tmp_path / "run", validate(sample_evidence(source)), raw=raw)
    assert sorted(p.name for p in (run / "raw").iterdir()) == ["S2.bin"]
    assert (run / "raw" / "S2.bin").read_bytes() == raw


def test_m12_rebuild_prunes_only_stale_source_files(tmp_path):
    run = pack.create(tmp_path / "run", validate(sample_evidence()))
    (run / "sources" / "S7.md").write_bytes(b"stale")
    (run / "sources" / "notes.md").write_bytes(b"user notes")
    pack.rebuild(run)
    assert sorted(p.name for p in (run / "sources").iterdir()) == ["S1.md", "notes.md"]


def test_m12_rebuild_writes_the_manifest_last(tmp_path, monkeypatch):
    run = pack.create(tmp_path / "run", validate(sample_evidence()))
    order = []
    real = pack.atomic_write

    def record(path, data):
        order.append(Path(path).name)
        return real(path, data)

    monkeypatch.setattr(pack, "atomic_write", record)
    pack.rebuild(run)
    assert order[-1] == "MANIFEST.json", order


def test_m12_an_existing_pack_with_raw_s1_still_loads_and_rebuilds(tmp_path):
    raw = b"raw page bytes"
    source = sample_source(sha256_raw=hashlib.sha256(raw).hexdigest())
    run = pack.create(tmp_path / "run", validate(sample_evidence(source)), raw=raw)
    assert (run / "raw" / "S1.bin").read_bytes() == raw
    pack.rebuild(run)
    assert pack.load(run)[1].sources[0].id == "S1"
    assert (run / "raw" / "S1.bin").read_bytes() == raw


# --- M13: model invariants and compatibility ---------------------------------


def _blocks(source: dict) -> dict[str, dict]:
    return {block["type"]: block for block in source["blocks"]}


def _mutate_heading_without_level(data):
    _blocks(data["sources"][0])["heading"]["level"] = None


def _mutate_heading_level_seven(data):
    _blocks(data["sources"][0])["heading"]["level"] = 7


def _mutate_paragraph_with_level(data):
    _blocks(data["sources"][0])["paragraph"]["level"] = 2


def _mutate_cell_without_table(data):
    _blocks(data["sources"][0])["table_cell"]["table_id"] = None


def _mutate_unknown_parent_source(data):
    data["sources"][0]["reached_from"] = "S2"
    data["sources"][0]["depth"] = 1


def _mutate_self_reference(data):
    data["sources"][0]["reached_from"] = "S1"


def _mutate_created_at(data):
    data["created_at"] = "yesterday"


def _mutate_created_without_zone(data):
    data["created_at"] = "2026-11-01T13:00:00"


def _mutate_fetched_at(data):
    data["sources"][0]["fetched_at"] = "2026-13-01T13:00:00Z"


INVALID = {
    "heading without level": _mutate_heading_without_level,
    "heading level 7": _mutate_heading_level_seven,
    "paragraph with level": _mutate_paragraph_with_level,
    "table cell without table id": _mutate_cell_without_table,
    "reached_from unknown source": _mutate_unknown_parent_source,
    "reached_from itself": _mutate_self_reference,
    "created_at not a timestamp": _mutate_created_at,
    "created_at without zone": _mutate_created_without_zone,
    "fetched_at impossible month": _mutate_fetched_at,
}


@pytest.mark.parametrize("name", sorted(INVALID))
def test_m13_models_reject_invalid_structure(name):
    data = sample_evidence()
    validate(data)
    INVALID[name](data)
    with pytest.raises(ValueError):
        validate(data)


# JSON Schema cannot compare one source's reached_from with the other source ids.
MODEL_ONLY = {"reached_from unknown source", "reached_from itself"}


@pytest.mark.parametrize("name", sorted(set(INVALID) - MODEL_ONLY))
def test_m13_schema_mirrors_the_model_invariants(name):
    from jsonschema import Draft202012Validator

    schema = json.loads((SCHEMA_DIR / "evidence.schema.json").read_bytes())
    validator = Draft202012Validator(
        schema, format_checker=Draft202012Validator.FORMAT_CHECKER
    )
    data = validate(sample_evidence()).model_dump()
    validator.validate(data)
    INVALID[name](data)
    assert not validator.is_valid(data), name


def test_m13_valid_structures_still_validate():
    parent = sample_source("S1")
    child = sample_source("S2", depth=1, reached_from="S1")
    deep = sample_source("S3")
    for block in deep["blocks"]:
        if block["type"] == "list_item":
            block["level"] = 9
        if block["type"] == "heading":
            block["level"] = 6
    evidence = validate(
        sample_evidence(
            parent, child, deep, created_at="2026-11-01T13:00:00.123456+05:30"
        )
    )
    assert [source.reached_from for source in evidence.sources] == [None, "S1", None]


def test_m13_every_fixture_and_determinism_pack_still_loads(tmp_path):
    from jsonschema import Draft202012Validator

    maker = load_tool("determinism_manifest")
    cases = maker.capture_cases(tmp_path / "packs")
    schemas = {
        name: Draft202012Validator(
            json.loads((SCHEMA_DIR / f"{name}.schema.json").read_bytes())
        )
        for name in ("evidence", "manifest")
    }
    assert len(cases) >= 20
    for name, (exit_code, run) in cases.items():
        assert run.is_dir(), (name, exit_code)
        _, evidence, raw = pack.load(run)
        assert evidence.model_dump() == json.loads(raw), name
        schemas["evidence"].validate(json.loads(raw))
        schemas["manifest"].validate(json.loads((run / "MANIFEST.json").read_bytes()))
        before = snapshot(run)
        pack.rebuild(run)
        assert snapshot(run) == before, name


# --- M14: trusted OS links above the root, strict links inside it ------------


def _trust(monkeypatch, paths: set[Path]) -> None:
    """Treat these entries as owned and writable only by an administrator."""
    real_parent = getattr(storage, "_trusted_parent", None)
    real_link = getattr(storage, "_trusted_link", None)

    def parent(path, info):
        return path in paths or bool(real_parent and real_parent(path, info))

    def link(path, info):
        return path in paths or bool(real_link and real_link(path, info))

    monkeypatch.setattr(storage, "_trusted_parent", parent, raising=False)
    monkeypatch.setattr(storage, "_trusted_link", link, raising=False)


@pytest.fixture
def os_layout(tmp_path, monkeypatch):
    """A fake OS tree: root/home -> root/mnt/home, with a user folder below it."""
    root = tmp_path.resolve() / "os"
    (root / "mnt" / "home" / "user" / "runs" / "r1" / "sources").mkdir(parents=True)
    (root / "home").symlink_to(root / "mnt" / "home", target_is_directory=True)
    admin = {root, *root.parents, root / "mnt", root / "mnt" / "home", root / "home"}
    _trust(monkeypatch, admin)
    # Trusted links are followed only above the home folder.
    monkeypatch.setenv("HOME", str(root / "home" / "user"))
    return root


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_m14_an_administrator_link_above_the_run_is_followed(os_layout):
    run = os_layout / "home" / "user" / "runs" / "r1"
    real = os_layout / "mnt" / "home" / "user" / "runs" / "r1"
    assert storage.directory_path(run) == real
    assert storage.directory_path(run / "new", fresh=True) == real / "new"
    assert (
        storage.directory_path(run / "missing" / "deeper")
        == real / "missing" / "deeper"
    )


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_m14_links_inside_user_folders_are_still_refused(os_layout, tmp_path):
    user = os_layout / "home" / "user"
    outside = tmp_path / "outside"
    outside.mkdir()
    sources = os_layout / "mnt" / "home" / "user" / "runs" / "r1" / "sources"
    sources.rmdir()
    sources.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="Symbolic links"):
        storage.directory_path(user / "runs" / "r1" / "sources")
    (os_layout / "mnt" / "home" / "user" / "alias").symlink_to(
        user / "runs", target_is_directory=True
    )
    with pytest.raises(ValueError, match="Symbolic links"):
        storage.directory_path(user / "alias" / "r1")


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_m14_a_user_link_in_an_administrator_folder_is_refused(tmp_path, monkeypatch):
    root = tmp_path.resolve() / "os"
    (root / "mnt" / "data").mkdir(parents=True)
    (root / "data").symlink_to(root / "mnt" / "data", target_is_directory=True)
    # The folder is trusted, but the link itself is not an administrator's.
    real_link = getattr(storage, "_trusted_link", None)
    _trust(monkeypatch, {root, *root.parents, root / "mnt", root / "mnt" / "data"})
    monkeypatch.setattr(
        storage,
        "_trusted_link",
        lambda path, info: bool(real_link and real_link(path, info)),
        raising=False,
    )
    with pytest.raises(ValueError, match="Symbolic links"):
        storage.directory_path(root / "data")


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_m14_a_trusted_link_that_points_into_a_user_link_is_refused(
    os_layout, monkeypatch
):
    user = os_layout / "mnt" / "home" / "user"
    (user / "escape").symlink_to(user / "runs", target_is_directory=True)
    shortcut = os_layout / "shortcut"
    shortcut.symlink_to(user / "escape", target_is_directory=True)
    _trust(monkeypatch, {os_layout, *os_layout.parents, os_layout / "mnt", shortcut})
    with pytest.raises(ValueError, match="Symbolic links"):
        storage.directory_path(os_layout / "shortcut" / "r1")


@pytest.mark.skipif(
    not (POSIX and Path("/tmp").is_symlink()), reason="needs the macOS /tmp alias"
)
def test_m14_macos_tmp_alias_still_resolves():
    assert storage.directory_path(Path("/tmp")) == Path("/private/tmp")


def test_m14_a_cloud_placeholder_is_not_a_link(tmp_path, monkeypatch):
    folder = tmp_path / "OneDrive"
    folder.mkdir()
    real = Path.lstat

    def fake(path, tag):
        info = real(folder)
        return SimpleNamespace(
            st_mode=info.st_mode,
            st_nlink=info.st_nlink,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
            st_reparse_tag=tag,
        )

    for tag, linked in (
        (0x9000001A, False),
        (0xA0000003, True),
        (0xA000000C, True),
        (0, True),
    ):
        monkeypatch.setattr(
            Path,
            "lstat",
            lambda self, tag=tag: fake(self, tag) if self == folder else real(self),
        )
        if linked:
            with pytest.raises(ValueError):
                storage._inspect(folder, directory=True)
        else:
            assert storage._inspect(folder, directory=True) is not None


@pytest.mark.skipif(os.name != "nt", reason="NTFS junctions exist only on Windows")
def test_m14_a_junction_at_or_above_home_is_followed_but_not_below(
    tmp_path, monkeypatch
):
    import _winapi

    real_home = tmp_path / "real-home"
    (real_home / "runs").mkdir(parents=True)
    alias = tmp_path / "home-alias"
    _winapi.CreateJunction(str(real_home), str(alias))
    monkeypatch.setenv("USERPROFILE", str(alias))
    monkeypatch.setenv("HOME", str(alias))
    assert storage.directory_path(alias / "runs") == real_home / "runs"
    inner = real_home / "inner"
    _winapi.CreateJunction(str(real_home / "runs"), str(inner))
    with pytest.raises(ValueError):
        storage.directory_path(alias / "inner")


# --- L3: atomic stage claim --------------------------------------------------


@pytest.mark.skipif(not POSIX, reason="Windows cannot replace a directory")
def test_l3_initialize_never_replaces_a_folder_that_appears_at_the_stage(
    tmp_path, monkeypatch
):
    stage = tmp_path / ".eatlas-collect-0123456789abcdef01234567"
    foreign: list[int] = []
    real_mkdir = os.mkdir

    def appear() -> None:
        if not foreign:
            real_mkdir(stage)
            foreign.append(stage.stat().st_ino)

    def mkdir(path, mode=0o777, *args, **kwargs):
        if Path(path) == stage:
            appear()
        return real_mkdir(path, mode, *args, **kwargs)

    # Before the fix, initialize renamed a prepared folder over the stage.
    real_replace = getattr(collection_state, "replace_path", None)

    def replace(staged, target):
        if Path(target) == stage:
            appear()
        return real_replace(staged, target)

    monkeypatch.setattr(os, "mkdir", mkdir)
    if real_replace is not None:
        monkeypatch.setattr(collection_state, "replace_path", replace)
    with pytest.raises((storage.OutputExists, FileExistsError)):
        collection_state.initialize(stage, {"schema_version": 1})
    assert stage.stat().st_ino == foreign[0]
    assert list(stage.iterdir()) == []


def test_l3_initialize_claims_a_private_stage_with_lock_and_state(tmp_path):
    stage = tmp_path / ".eatlas-collect-0123456789abcdef01234567"
    collection_state.initialize(stage, {"schema_version": 1})
    assert sorted(p.name for p in stage.iterdir()) == [
        "lock",
        "observations",
        "run.json",
    ]
    if POSIX:
        assert stat.S_IMODE(stage.stat().st_mode) == 0o700
    assert [p.name for p in tmp_path.iterdir()] == [stage.name]


def test_l3_a_failed_initialize_leaves_nothing_behind(tmp_path, monkeypatch):
    stage = tmp_path / ".eatlas-collect-0123456789abcdef01234567"
    real = collection_state.atomic_write

    def fail_state(path, data):
        if Path(path).name == "run.json":
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(path, data)

    monkeypatch.setattr(collection_state, "atomic_write", fail_state)
    with pytest.raises(OSError):
        collection_state.initialize(stage, {"schema_version": 1})
    assert list(tmp_path.iterdir()) == []


# --- 8.B.11: stale temporaries, lock bounds, error mapping -------------------


def test_gc_doctor_fix_removes_only_stale_unlocked_temporaries(profile):  # noqa: F811
    cli("setup", "--yes")
    owned = managed()
    run = capture_run()
    stale_file = owned["runs"] / ".eatlas-abcd1234"
    stale_file.write_bytes(b"partial write")
    stale_dir = owned["runs"] / ".eatlas-k2_x9zzq"
    (stale_dir / "run" / "sources").mkdir(parents=True)
    (stale_dir / "run" / "sources" / "S1.md").write_bytes(b"partial pack")
    in_run = run / "sources" / ".eatlas-qqqqqqqq"
    in_run.write_bytes(b"partial source")
    in_config = owned["config"] / ".eatlas-cfgcfgcf"
    in_config.write_bytes(b"partial config")
    fresh = owned["runs"] / ".eatlas-fresh000"
    fresh.write_bytes(b"in progress")
    keep = [
        owned["runs"] / ".eatlas-notes",
        owned["runs"] / ".eatlas-collect-0123456789abcdef01234567",
        owned["data"] / ".eatlas-uninstall-0123456789abcdef0123456789abcdef",
        owned["runs"] / "eatlas-abcd1234",
    ]
    keep[0].write_bytes(b"a user file with a similar name")
    collection_state.initialize(keep[1], CHECKPOINT)
    keep[2].mkdir()
    keep[3].write_bytes(b"not hidden")
    for path in (stale_file, stale_dir, in_run, in_config, *keep):
        age(path)
    report = cli("doctor", expected=5)
    flagged = {Path(check["path"]) for check in checks(report, "STALE_TEMP")}
    assert flagged == {stale_file, stale_dir, in_run, in_config}
    assert stale_file.exists() and stale_dir.exists()
    repaired = doctor("--fix")
    assert {Path(c["path"]) for c in checks(repaired, "STALE_TEMP")} == flagged
    assert all(c["status"] == "fixed" for c in checks(repaired, "STALE_TEMP"))
    for path in flagged:
        assert not os.path.lexists(path), path
    assert fresh.read_bytes() == b"in progress"
    for path in keep:
        assert os.path.lexists(path), path
    assert (run / "evidence.json").is_file()


def test_gc_skips_temporaries_inside_a_locked_collection(profile):  # noqa: F811
    cli("setup", "--yes")
    runs = managed()["runs"]
    stage = runs / ".eatlas-collect-0123456789abcdef01234567"
    collection_state.initialize(stage, CHECKPOINT)
    temporary = stage / "observations" / ".eatlas-obsobsob"
    temporary.write_bytes(b"partial observation")
    age(temporary)
    with collection_state.locked(stage):
        doctor("--fix")
        assert temporary.exists()
    repaired = doctor("--fix")
    assert [Path(c["path"]) for c in checks(repaired, "STALE_TEMP")] == [temporary]
    assert not temporary.exists()
    assert (stage / "run.json").is_file() and (stage / "lock").is_file()


def test_gc_doctor_fix_never_moves_a_collection_that_holds_its_lock(profile):  # noqa: F811
    cli("setup", "--yes")
    runs = managed()["runs"]
    stage = runs / ".eatlas-collect-0123456789abcdef01234567"
    collection_state.initialize(stage, {**CHECKPOINT, "status": "unknown"})
    before = snapshot(stage)
    with collection_state.locked(stage):
        result = doctor("--fix")
    # Compare after release: Windows refuses reads of a byte-range-locked file.
    assert stage.is_dir() and snapshot(stage) == before
    [busy] = checks(result, "COLLECTION_IN_PROGRESS")
    assert busy["status"] == "info" and busy["path"] == str(stage)


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_gc_never_follows_a_link_inside_a_stale_temporary(profile, tmp_path):  # noqa: F811
    cli("setup", "--yes")
    runs = managed()["runs"]
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"user data")
    temporary = runs / ".eatlas-linklink"
    temporary.mkdir()
    (temporary / "link").symlink_to(outside)
    age(temporary)
    result = cli("doctor", "--fix", expected=5)
    assert [Path(c["path"]) for c in checks(result, "UNSAFE_PATH")] == [temporary]
    assert outside.read_bytes() == b"user data"
    assert (temporary / "link").is_symlink()


def test_lock_doctor_fix_fails_fast_when_another_command_holds_the_lock(profile):  # noqa: F811
    from evidence_atlas.setup import Profile, install_lock

    cli("setup", "--yes")
    with install_lock(Profile.current()):
        started = time.monotonic()
        typed_error(cli("doctor", "--fix", expected=5), "INSTALL_BUSY")
        typed_error(cli("uninstall", "--yes", expected=5), "INSTALL_BUSY")
        assert time.monotonic() - started < 10


def test_lock_a_busy_collection_fails_fast(tmp_path):
    stage = tmp_path / ".eatlas-collect-0123456789abcdef01234567"
    collection_state.initialize(stage, {"schema_version": 1})
    with collection_state.locked(stage):
        started = time.monotonic()
        with (
            pytest.raises(ValueError, match="already in progress"),
            collection_state.locked(stage),
        ):
            pass
        assert time.monotonic() - started < 5


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (errno.ENAMETOOLONG, "PATH_TOO_LONG"),
        (errno.EROFS, "READ_ONLY_FILESYSTEM"),
        (errno.EACCES, "PATH_UNAVAILABLE"),
        (errno.EPERM, "PATH_UNAVAILABLE"),
    ],
)
def test_errors_map_filesystem_codes(code, expected):
    problem = filesystem_problem(OSError(code, os.strerror(code), "/some/path"))
    assert problem.code == expected
    assert problem.next_action


# --- Wave 2.1 follow-up: staging index and reports ---------------------------


def test_staging_folder_keeps_an_index_of_original_paths(profile, monkeypatch):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    targets = [path for path, _ in plan.files if path.name != "install.lock"]
    first = targets[0]
    real_rename = os.rename
    calls = {"n": 0}

    def rename(src, dst):
        if Path(src) in targets:
            calls["n"] += 1
            if calls["n"] == 2:
                first.write_bytes(b"new user file\n")
                raise OSError(errno.EIO, "Input/output error", str(src))
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", rename)
    with pytest.raises(Exception) as caught:
        uninstall_module.apply_uninstall(current, plan)
    assert getattr(caught.value, "code", None) == "UNINSTALL_INCOMPLETE"
    [staging] = home.rglob(".eatlas-uninstall-*")
    index = json.loads((staging / "index.json").read_bytes())
    entries = {entry["name"]: entry["original"] for entry in index["files"]}
    assert entries["0"] == str(first)
    assert (staging / "0").is_file()
    assert "index.json" in str(caught.value)


def _leftover_staging(root: Path, original: Path) -> Path:
    staging = root / f"{uninstall_module.STAGING_PREFIX}{'a' * 32}"
    staging.mkdir(parents=True)
    (staging / "0").write_bytes(b"staged skill")
    (staging / "index.json").write_text(
        json.dumps(
            {"schema_version": 1, "files": [{"name": "0", "original": str(original)}]}
        ),
        encoding="utf-8",
    )
    return staging


def test_doctor_and_uninstall_report_leftover_staging_folders(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    original = installed_paths(home)[0]
    in_agent_root = _leftover_staging(home / ".claude" / "skills", original)
    in_state_root = _leftover_staging(managed()["data"], managed()["config_file"])
    before = {path: snapshot(path) for path in (in_agent_root, in_state_root)}
    for args in (("doctor",), ("doctor", "--fix")):
        report = cli(*args, expected=5)
        found = {Path(c["path"]): c for c in checks(report, "UNINSTALL_STAGING_LEFT")}
        assert set(found) == {in_agent_root, in_state_root}
        assert str(original) in found[in_agent_root]["message"]
        assert "index.json" in found[in_agent_root]["next_action"]
    assert {path: snapshot(path) for path in before} == before
    preview = cli("uninstall")
    kept = {Path(entry["path"]): entry["reason"] for entry in preview["keep"]}
    assert kept[in_agent_root] == uninstall_module.STAGING_FOUND
    assert kept[in_state_root] == uninstall_module.STAGING_FOUND
    result = cli("uninstall", "--yes")
    assert result["status"] == "uninstalled"
    assert {path: snapshot(path) for path in before} == before


# --- Review follow-up: the evidence cap -------------------------------------


def _one_source_pack_bytes(data: bytes, format_name: str) -> int:
    from evidence_atlas.models import Limits

    source = capture_source(
        data, format_name, source_id="S1", title="t", fetched_at=STAMP
    )
    evidence = Evidence(created_at=STAMP, limits=Limits(max_urls=1), sources=[source])
    return len(pack.json_bytes(evidence.model_dump()))


# Inputs that make the most JSON per input byte: one block per 3 or 4 bytes,
# empty table cells, nested marks, links and escaped control characters.
ADVERSARIAL = {
    "text blocks": (b"a\n\n" * 3000, "text"),
    "text control characters": (b"\x01\n\n" * 3000, "text"),
    "text one escaped block": (b"\x01" * 9000, "text"),
    "html paragraphs": (b"<p>a" * 3000, "html"),
    "html empty cells": (b"<table><tr>" + b"<td>" * 3000, "html"),
    "html header cells": (b"<table><tr>" + b"<th>a" * 3000, "html"),
    "html cells with marks": (b"<table><tr>" + b"<td><b>a" * 3000, "html"),
    "html list marks": (b"<ul>" + b"<li><b>a" * 3000, "html"),
    "html nested marks": (b"<p>" + (b"<i>" * 100 + b"a" + b"</i>" * 100) * 50, "html"),
    "html links": (b"<p>" + b"<a href=b>a</a>" * 3000, "html"),
    "html control entities": (b"<p>" + b"&#1;" * 3000, "html"),
}


def test_review_cap_admits_the_largest_text_pack_eatlas_writes():
    """A 5 MiB text of "a\\n\\n" made a ~593 MB evidence.json that load() refused."""
    from evidence_atlas.models import MAX_BYTES, MAX_SOURCES

    data = b"a\n\n" * 3000
    per_byte = _one_source_pack_bytes(data, "text") / len(data)
    assert pack.MAX_EVIDENCE_BYTES >= MAX_SOURCES * MAX_BYTES * per_byte


@pytest.mark.parametrize("name", sorted(ADVERSARIAL))
def test_review_cap_derivation_covers_adversarial_sources(name):
    data, format_name = ADVERSARIAL[name]
    written = _one_source_pack_bytes(data, format_name)
    assert written <= pack.evidence_cap(max_sources=1, max_bytes=len(data)), name


def test_review_cap_record_bound_covers_the_largest_block():
    from evidence_atlas.models import Block, TableSpan

    big = 9_999_999  # more blocks than 5 MiB of input can make
    block = Block(
        id=f"B{big}",
        type="table_cell",
        text="",
        normalized_text_sha256="0" * 64,
        parent=f"B{big - 1}",
        spans=TableSpan(row=big, col=big, rowspan=65534, colspan=1000, header=True),
        table_id=big,
    )
    nested = {"sources": [{"blocks": [block.model_dump(), block.model_dump()]}]}
    single = {"sources": [{"blocks": [block.model_dump()]}]}
    one = len(pack.json_bytes(nested)) - len(pack.json_bytes(single))
    assert one <= pack.MAX_RECORD_JSON_BYTES


def test_review_cap_is_derived_from_the_model_limits():
    from evidence_atlas.models import MAX_BYTES, MAX_SOURCES

    assert pack.MAX_EVIDENCE_BYTES == pack.evidence_cap(
        max_sources=MAX_SOURCES, max_bytes=MAX_BYTES
    )
    assert pack.evidence_cap(max_sources=2, max_bytes=10) < pack.evidence_cap(
        max_sources=2, max_bytes=11
    )
    assert pack.MAX_EVIDENCE_BYTES < 1024**4


def test_review_an_oversized_pack_gets_a_clear_error(tmp_path, monkeypatch):
    from click.testing import CliRunner

    from evidence_atlas.cli import main

    run = pack.create(tmp_path / "run", validate(sample_evidence()))
    size = (run / "evidence.json").stat().st_size
    monkeypatch.setattr(pack, "MAX_EVIDENCE_BYTES", size - 1)
    with pytest.raises(pack.EvidenceTooLarge, match="larger than"):
        pack.load(run)
    result = CliRunner().invoke(main, ["pack", str(run), "--json"])
    assert result.exit_code == 2
    assert "evidence.json is larger than" in result.output


def test_review_doctor_fix_never_moves_an_oversized_valid_run(profile, monkeypatch):  # noqa: F811
    cli("setup", "--yes")
    run = capture_run()
    size = (run / "evidence.json").stat().st_size
    monkeypatch.setattr(pack, "MAX_EVIDENCE_BYTES", size - 1)
    before = snapshot(run)
    quarantine = managed()["quarantine"]
    for args in ((), ("--fix",)):
        result = doctor(*args)
        assert run.is_dir() and snapshot(run) == before, checks(
            result, "ENV_STATE_CORRUPT"
        )
        assert not any(quarantine.iterdir())
        assert not checks(result, "ENV_STATE_CORRUPT")
        [problem] = checks(result, "EVIDENCE_TOO_LARGE")
        assert problem["status"] == "problem" and problem["path"] == str(run)
        assert problem["next_action"]


# --- Review follow-up: links inside trusted roots when running as root ------


def _as_root(monkeypatch) -> None:
    """Every folder and link looks owned by root, as for a process with uid 0."""
    monkeypatch.setattr(storage, "_trusted_parent", lambda path, info: True)
    monkeypatch.setattr(storage, "_trusted_link", lambda path, info: True)


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_review_root_owned_links_inside_a_run_are_refused(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    outside = tmp_path / "outside"
    outside.mkdir()
    runs = [home / "runs" / "r1", tmp_path / "elsewhere" / "r1"]
    for run in runs:
        run.parent.mkdir(parents=True)
        pack.create(run, validate(sample_evidence()))
        for item in (run / "sources").iterdir():
            item.unlink()
        (run / "sources").rmdir()
        (run / "sources").symlink_to(outside, target_is_directory=True)
    _as_root(monkeypatch)
    for run in runs:
        with pytest.raises(storage.UnsafePath):
            storage.directory_path(run / "sources")
        with pytest.raises(storage.UnsafePath):
            pack.rebuild(run)
    assert list(outside.iterdir()) == []


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_review_root_owned_links_in_state_roots_are_refused(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".local").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (home / ".local" / "share").symlink_to(outside, target_is_directory=True)
    monkeypatch.setenv("HOME", str(home))
    _as_root(monkeypatch)
    with pytest.raises(storage.UnsafePath):
        storage.directory_path(home / ".local" / "share" / "evidence-atlas")
    # The home folder itself and its strict ancestors are still followed.
    alias = tmp_path / "home-alias"
    alias.symlink_to(home, target_is_directory=True)
    monkeypatch.setenv("HOME", str(alias))
    assert storage.directory_path(alias) == home


@pytest.mark.skipif(not POSIX, reason="symlinks need privileges on Windows")
def test_review_doctor_fix_never_heals_through_a_root_owned_link(
    profile,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    cli("setup", "--yes")
    run = capture_run()
    outside = tmp_path / "outside"
    outside.mkdir()
    (run / "sources" / "S1.md").unlink()
    (run / "sources").rmdir()
    (run / "sources").symlink_to(outside, target_is_directory=True)
    _as_root(monkeypatch)
    result = doctor("--fix")
    assert list(outside.iterdir()) == []
    assert [Path(c["path"]) for c in checks(result, "UNSAFE_PATH")] == [run]
    assert (run / "sources").is_symlink()


# --- Review follow-up: read-only locking, report template, task 2.3 names ---


def test_review_plain_doctor_never_holds_a_collection_lock(profile, monkeypatch):  # noqa: F811
    from evidence_atlas import doctor as doctor_module

    cli("setup", "--yes")
    stage = managed()["runs"] / ".eatlas-collect-0123456789abcdef01234567"
    collection_state.initialize(stage, CHECKPOINT)
    real = doctor_module._run_checks
    collected = []

    def run_checks(profile, path, *, fix):
        if path == stage:
            # A collection that starts while doctor checks the stage.
            with collection_state.locked(stage):
                collected.append(path)
        return real(profile, path, fix=fix)

    monkeypatch.setattr(doctor_module, "_run_checks", run_checks)
    result = doctor()
    assert collected == [stage], result
    assert not checks(result, "ENV_STATE_CORRUPT")


def test_review_heal_keeps_an_edited_report_template(profile):  # noqa: F811
    cli("setup", "--yes")
    run = capture_run()
    template = run / "REPORT_TEMPLATE.md"
    template.write_bytes(b"# My report\n\nNotes the user wrote.\n")
    manifest = (run / "MANIFEST.json").read_bytes()
    (run / "MANIFEST.json").unlink()
    repaired = doctor("--fix")
    assert checks(repaired, "RUN_DERIVED_DRIFT")[0]["status"] == "fixed"
    assert template.read_bytes() == b"# My report\n\nNotes the user wrote.\n"
    assert _same_manifest(run / "MANIFEST.json", manifest)
    template.unlink()
    (run / "INDEX.md").unlink()
    doctor("--fix")
    assert template.read_bytes() == pack.REPORT_TEMPLATE.encode("utf-8")


def _same_manifest(path: Path, expected: bytes) -> bool:
    have, want = json.loads(path.read_bytes()), json.loads(expected)
    have.pop("tool_version")
    want.pop("tool_version")
    return have == want


def _retired(runs: Path, state: bytes | None = None) -> Path:
    retired = runs / f".eatlas-retired-{'0123456789abcdef' * 2}"
    (retired / "observations").mkdir(parents=True)
    (retired / "lock").write_bytes(b"\0")
    (retired / "run.json").write_bytes(
        state if state is not None else json.dumps(CHECKPOINT).encode()
    )
    return retired


def test_review_retired_stages_are_swept_only_when_stale_and_unlocked(profile):  # noqa: F811
    cli("setup", "--yes")
    runs = managed()["runs"]
    retired = _retired(runs, b"left by a published collection")
    before = snapshot(retired)
    fresh = doctor("--fix")
    assert not checks(fresh, "ENV_STATE_CORRUPT") and not checks(fresh, "STALE_TEMP")
    assert snapshot(retired) == before
    age(retired)
    with collection_state.locked(retired):
        held = doctor("--fix")
    assert snapshot(retired) == before  # read after release (Windows locks)
    assert not checks(held, "ENV_STATE_CORRUPT")
    report = doctor()
    assert [Path(c["path"]) for c in checks(report, "STALE_TEMP")] == [retired]
    assert not checks(report, "ENV_STATE_CORRUPT")
    repaired = doctor("--fix")
    assert [c["status"] for c in checks(repaired, "STALE_TEMP")] == ["fixed"]
    assert not retired.exists()
    assert not any(managed()["quarantine"].iterdir())


def test_review_a_stage_with_a_valid_backup_is_resumable(profile):  # noqa: F811
    cli("setup", "--yes")
    stage = managed()["runs"] / ".eatlas-collect-0123456789abcdef01234567"
    collection_state.initialize(stage, CHECKPOINT)
    (stage / "run.json").write_bytes(b'{"schema_version": 1, "torn')
    (stage / "run.json.bak").write_bytes(json.dumps(CHECKPOINT).encode())
    before = snapshot(stage)
    for args in ((), ("--fix",)):
        result = doctor(*args)
        [resumable] = checks(result, "COLLECTION_RESUMABLE")
        assert resumable["status"] == "info" and resumable["path"] == str(stage)
        assert not checks(result, "ENV_STATE_CORRUPT")
        assert snapshot(stage) == before
    (stage / "run.json.bak").write_bytes(b"also damaged")
    damaged = doctor()
    assert [c["path"] for c in checks(damaged, "ENV_STATE_CORRUPT")] == [str(stage)]


def test_review2_load_does_not_allocate_the_whole_cap(tmp_path):
    # Second review: read(MAX_EVIDENCE_BYTES + 1) asked for a ~45 GiB buffer
    # on every load; Linux refuses that with MemoryError.
    import tracemalloc

    from click.testing import CliRunner

    from evidence_atlas.cli import main
    from evidence_atlas.pack import load

    run = tmp_path / "small"
    result = CliRunner().invoke(main, ["capture", "-", "--out", str(run)], input="A.")
    assert result.exit_code == 0, result.output
    tracemalloc.start()
    try:
        load(run)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 64 * 1024 * 1024, peak


def test_review2_backup_must_validate_as_a_checkpoint():
    from evidence_atlas.doctor import _checkpoint_shape

    loose = (
        b'{"schema_version": 1, "collection_id": "c", "settings": {},'
        b' "created_at": "2026-01-01T00:00:00Z"}'
    )
    assert not _checkpoint_shape(loose)


def test_review3_a_file_growing_during_the_read_is_reported(tmp_path, monkeypatch):
    import os

    from evidence_atlas import pack

    path = tmp_path / "evidence.json"
    path.write_bytes(b"{}")
    real_fstat = os.fstat

    def growing(fd):
        result = real_fstat(fd)
        path.write_bytes(b"{}" + b" " * 50)
        return result

    monkeypatch.setattr(pack.os, "fstat", growing)
    with pytest.raises(ValueError, match="changed while it was being read"):
        pack._read_capped(path)
