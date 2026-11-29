# Wave 2 · Task 2.1 · Setup rollback, staged uninstall, dry-run and folder reports
Branch `fix/wave2-task1-setup-uninstall`, from `main` at `fc47009` (the merge of PR #12). Findings SH-01 (audit section 8.B item 7), M19 and M20 from the [audit](../audit/evidence-atlas-audit.md).
Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5.
## Baseline
On `fc47009`, the offline suite gave 699 passed and 11 skipped, and the loopback suite gave 5 passed.
## Regressions first
The new tests are in `tests/test_m6_transactions.py`. They use the same temporary HOME and profile fixture as `tests/test_uninstall.py`, and inject faults by replacing `atomic_write` in `evidence_atlas.setup`, or `os.rename` and `Path.unlink`. On unmodified `src/`, 21 of the 23 runnable cases failed. One Windows junction case is skipped off Windows. The 2 cases that passed are kept as guards.
| Finding | Observed failure before the fix |
| --- | --- |
| SH-01 setup | A fresh `setup --yes` whose 2nd skill-file write failed with `ENOSPC` left 12 extra entries, including the manifest, the lock, the first skill file and its folders. After installing, editing every skill and rerunning `setup --yes`, the same fault overwrote the first edited file with the bundle bytes, updated the manifest and left a backup. When the manifest write failed, the folders and the lock remained. When another writer changed a new file and a later write failed, setup did no rollback at all: the 2nd file stayed, which the test counts as a failure. |
| SH-01 uninstall | A skill edited, hardlinked or replaced by a symlink after planning raised the expected error. Every file planned before it had already been deleted and the manifest rewritten. With an `EIO` or `EXDEV` on the 2nd removal, the 1st file was already gone. No staging folder was used. With `install.lock` missing, `apply_uninstall` ran without taking the lock. A refused run without a lock file deleted files as well. |
| M19 | A planned folder that looked like a junction after planning (simulated with `_linked`) was removed by `rmdir()`. A symlink swapped in for `runs/` was reported in `remove` and in `keep` (`folder still holds files`). The same double report happened for `quarantine/`, the data folder and a skill folder that gained a file after planning. It happened through the CLI too. |
| M20 | `setup --dry-run` on a profile with an edited skill exited 0 with a backup plan, but plain `setup` exits 5 with `SKILL_CONFLICT`. On a profile that already held the bundle bytes without a manifest, the preview listed `adopt`, which plain `setup` does not do. `setup --uninstall` listed only `kind == "skill"` entries in `changes`, leaving out the manifest, config, lock and folders. |
Guards that passed before the fix:
- `test_m20_dry_run_with_yes_previews_the_backup_path` passes because the old code always previewed with `yes=True`.
- `test_staged_uninstall_waits_for_nobody_and_changes_nothing_when_busy` passes because the lock file existed, so the old code locked.
## Change
- `setup.py`:
  - On a write, setup now creates folders and writes skill, backup and config files first, then commits `save_manifest()` once at the end.
  - `_Rollback` keeps the log `list[tuple[Path, bytes | None]]` of prior bytes, the bytes it wrote, and the folders it created.
  - On any exception, `_Rollback` replays the log in reverse. A new file is removed and an updated file gets its prior bytes back. Only files that still hold the bytes setup wrote are touched. New folders are removed only if they are empty and are not links. If one restore fails, the replay stops so the earlier backup of that file is not deleted.
  - When setup created the lock file, `_locked_setup` removes it after a failure, along with any data folders it created. Only a command that acquired the lock does this. An `INSTALL_BUSY` failure never removes another command's lock.
  - `--dry-run` now passes the caller's `yes` instead of `True`. Without `--yes`, a preview raises the same `SKILL_CONFLICT` as plain `setup` and no longer lists `adopt`.
  - `setup --uninstall` lists every removed entry in `changes`.
- `uninstall.py`:
  - `apply_uninstall` always takes `install_lock` (creating the lock file if it is missing) unless the plan is empty. An empty plan returns at once and writes nothing, so a repeated uninstall stays byte-for-byte idempotent.
  - Under the lock it first checks every planned file. Folders above it must not be links, and the file must be a regular file with a single link. A skill must still match its recorded hash. Nothing changes before all checks pass.
  - The files are then renamed, never copied, into `.eatlas-uninstall-<uuid>`. That staging folder is created with mode 0700 (enforced on POSIX) in the file's agent skills root, or in the outermost state root that holds it. If the file and the staging folder have different `st_dev`, it raises `EXDEV`, and a rename that crosses mounts fails the same way.
  - Each staged file is checked again after the move, so a swap between the check and the rename is caught.
  - On any error, every staged file is renamed back. A file is not restored over a path that someone else has since filled. In that case uninstall raises `UNINSTALL_INCOMPLETE` and names the staging folder.
  - The manifest commit is its unlink, or `save_manifest` when the plan keeps the manifest. Staged files and the staging folders are deleted only after that commit. A staging folder that cannot be deleted is reported in `keep` as `uninstall staging folder; delete it by hand`.
  - M19: before each `rmdir()`, the folder is checked again with `directory_path` and `_linked`. A link or junction is kept as `symbolic or hard link; not followed`. After apply, `plan.directories` holds only folders that were actually removed, so no folder appears in both `remove` and `keep`.
## Gates
| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (116 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 723 passed, 12 skipped. The 24 new passes are the 23 transaction cases and 1 docs-link case for this note. The 12 skips are the baseline 11 plus the Windows-only junction case. |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `python3 tools/determinism_manifest.py` | 24 cases, byte-identical to the output on unmodified `src/` |
| `uv build` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |
`claude plugin validate .` was not run because skill and plugin files are unchanged.
## Untested
- Windows and Linux run only in CI. `test_m19_a_real_junction_swapped_in_for_a_folder_is_left_alone` runs only on Windows. Elsewhere, junctions are simulated by patching `_linked`.
- A real second volume or bind mount was not available. The cross-volume path is covered by an injected `EXDEV` on the 2nd rename.
- (Resolved in `e8eb132`: the CLI now accepts `setup --dry-run --yes`.)
- If `ensure_private` tightens the mode of a folder that already existed, a rollback does not restore the old mode. Folder mtimes are not restored either. The byte-identity tests compare entry types, file bytes and link targets.
- A crash during uninstall, before the commit, leaves files in `.eatlas-uninstall-*`. They are recoverable there. A later uninstall keeps a staging folder in a state root as unrelated, and does not scan one in an agent skills root. Automatic cleanup of such folders belongs to audit item 8.B.11.

## Coordinator follow-up

The executor could not change `cli.py`, which rejected `--dry-run --yes` with `INVALID_OPTIONS`. The coordinator added `test_m20_cli_dry_run_with_yes_previews_the_backup_path`, which failed before the change with exit 2 and `INVALID_OPTIONS`. The coordinator then let `setup --dry-run --yes` preview the backup-and-replace path. `--uninstall` still cannot be combined with either option (`test_setup_uninstall_still_cannot_combine_with_other_options`). The README now mentions `--yes` for previewing replaced edits. M20 is fully fixed. After this change the offline suite gave 725 passed and 12 skipped.

## Review verdict

The read-only `semantic_reviewer` returned **APPROVE** with no blocking findings. It probed rollback after interrupted and ENOSPC setups, a KeyboardInterrupt and an EIO during staging, lock release, where the staging folder is placed, a cross-volume EXDEV, `.eatlas-uninstall-*` folders left behind by a crash, and CLI output. In every probe the profile was restored byte-identical, or the other writer's bytes survived. The `--dry-run --yes` limitation that the earlier Untested list mentioned is fixed in `e8eb132`. See Coordinator follow-up.

Non-blocking notes recorded as follow-ups:
- **Task 2.2 (`doctor.py`, orphan GC):** staged files are named `0`, `1`, … with no index of their original paths, so the "move them back by hand" instruction cannot be followed. `uninstall` and `doctor` should also report any leftover `.eatlas-uninstall-*` folder.
- **Restore without replace:** on POSIX, restore could use a no-replace move (`os.link` plus `unlink`), falling back to `rename`, to close the check-then-rename gap. The gap is not exploitable, because it is reachable only on the failure path by the same user.
- **Lock file:** deleting the lock file after release has a small race. This existed before for uninstall, and a concurrent setup fails and rolls back.
- **Planning without the lock:** planning still runs before the lock is taken. A setup that adds an agent root between plan and apply leaves those files without ownership records. Nothing is deleted.

CI on the 12 OS/Python lanes is recorded in the pull request.
