# README research, December 2026

Before the 0.1.0 README rewrite we read six well-regarded READMEs to see what a stranger meets on the first screen and how fast they understand the tool. The notes are our own summary. No text or images were copied.

| README | First screen | Time to "I get it" |
| --- | --- | --- |
| [obra/superpowers](https://github.com/obra/superpowers) | Title, an abstract one-line pitch, then a long table of contents | Slow: the pitch does not say what the tool does, so you read the workflow section to find out |
| [charmbracelet/vhs](https://github.com/charmbracelet/vhs) | A light or dark header image, three badges, a one-line tagline, then a GIF that the tool recorded of itself | Seconds: the GIF shows the input file and the output side by side |
| [astral-sh/uv](https://github.com/astral-sh/uv) | Three badges, a tagline, a benchmark chart with light and dark versions, then a short highlights list | Seconds for "fast package manager"; the details come from real console transcripts per feature |
| [BurntSushi/ripgrep](https://github.com/BurntSushi/ripgrep) | A dense first paragraph, badges and a screenshot of real output | Fast, but only for readers who already know grep |
| [microsoft/playwright-mcp](https://github.com/microsoft/playwright-mcp) | One sentence on what it is, then how it differs from its CLI sibling | Fast: the positioning paragraph answers "why this one" before installation |
| [matiassingers/awesome-readme](https://github.com/matiassingers/awesome-readme) | A curated list, not a product | Not applicable; we used its lists of recurring elements |

## Patterns worth copying

- **A demo made by the tool's real run.** vhs records its own GIF from a committed `.tape` file and links the tape, so anyone can regenerate it. For a tool that rejects fabricated evidence this is the only acceptable kind of demo.
- **Light and dark images through `<picture>`.** vhs and uv ship two versions of each header or chart. A plain `<img>` fallback keeps them visible where `<picture>` is not supported.
- **A short highlights list, then real transcripts.** uv shows each feature as a command followed by its actual output, not as an adjective.
- **Say who should not use it.** ripgrep has a "why shouldn't I use this" section. Honest limits make the claims that remain more credible.
- **Standard config first, per-client details folded.** playwright-mcp gives the common setup once and puts each client's variant in a `<details>` block, which keeps the page short without hiding anything.
- **A numbered workflow.** superpowers explains the loop as a few numbered steps, which suits a capture, draft, verify tool.
- **Disclose what leaves the machine.** superpowers and playwright-mcp both say plainly what data is collected or sent. We say "nothing" and name the only two commands that use the network.
- **Reproducible numbers.** ripgrep and uv link the benchmark method and data next to the numbers.
- **Recurring elements (awesome-readme):** a logo or banner, a one or two line description, a small set of badges, a demo near the top, installation and usage with copy-paste commands, links to deeper docs, an FAQ, contributing and license sections, and diagrams for anything with moving parts. VHS is the tool the list names for terminal GIFs.

## Patterns to avoid

- **An abstract tagline.** A pitch that needs the next three sections to make sense loses the reader. Ours must say what the check does.
- **A table of contents above the content.** On a page under 250 lines the headings are enough.
- **Long inline references.** vhs and playwright-mcp each embed a full option reference. We link to [docs/cli-and-mcp.md](../cli-and-mcp.md) instead.
- **Speed and superlative claims without a measured source.** Every number on our page must come from a committed result file or a CI run.
- **A wall of install methods.** ripgrep lists many package managers. We have one install path for the CLI, show the plugin commands only for the four agents with a marketplace or clone install, and link the rest.
- **Mermaid diagrams.** They render on GitHub but not on PyPI, and the README is also the PyPI project page. We use hand-written SVG files with absolute URLs instead.

## What the rewrite takes from this

1. A banner, a tagline that states the check, at most three badges and the vhs-recorded GIF at the top.
2. A "How it works" diagram in light and dark SVG, plus three plain steps.
3. A copy-paste example whose output matches the recorded transcript.
4. A "Works with" table that copies the tested status from [docs/agents.md](../agents.md), with the plugin commands for the main agents shown in full, not folded. The owner preferred visible commands to collapsible blocks.
5. A limitations section and an FAQ, so the honest limits sit next to the claims.
