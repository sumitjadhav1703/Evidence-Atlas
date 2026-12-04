# Evidence Atlas 0.1.0 release notes (draft)

A draft for the owner to paste into the GitHub Release in step 6 of [RELEASE.md](RELEASE.md). Edit freely. Every claim below is also in the README or [CHANGELOG.md](../../CHANGELOG.md).

---

Evidence Atlas is a command-line tool, `eatlas`, plus two agent skills. It captures sources into evidence packs split into anchored blocks, and `eatlas check` compares every double-quoted phrase in a Markdown report with the block it cites. When the words are not there, the check fails with exit code 4, so an agent can fix the report before anyone reads it.

This is the first release.

## Install

```text
uv tool install evidence-atlas
eatlas setup --yes
```

`eatlas setup --dry-run` shows every file setup would write. Plugin installs for Claude Code, Codex, GitHub Copilot CLI, Antigravity CLI and other agents are in [docs/agents.md](../agents.md).

## What is in 0.1.0

- `capture` and `collect` write evidence packs from files, standard input and approved public URLs. Collection checks robots.txt and refuses private, loopback and cloud metadata addresses at connect time.
- `check` and `cite` verify and find anchored quotes. `read`, `show` and `export` (Markdown and DOCX) let people and agents read the pack.
- `setup`, `doctor` and `uninstall` install, repair and remove the bundled skills, and record every file they write.
- `eatlas mcp` is an opt-in MCP server over standard input and output.
- Python 3.11 to 3.14 on Windows, Linux and macOS.

## What it does not do

- A found quote is not a true claim. The check confirms the quoted words are in the cited block, not that the report reads them in context.
- Paraphrases without quotes are checked only for a valid anchor.
- No model or provider calls and no telemetry. The network is used only to capture a URL and by `collect`.

## Verifying this release

The wheel and sdist were built once by the release workflow, smoke-tested with `uv tool install` and published through PyPI trusted publishing. Each file has a GitHub build provenance attestation:

```text
gh attestation verify evidence_atlas-0.1.0-py3-none-any.whl --repo sumitjadhav1703/Evidence-Atlas
```

Report security problems privately as described in [SECURITY.md](../../SECURITY.md).
