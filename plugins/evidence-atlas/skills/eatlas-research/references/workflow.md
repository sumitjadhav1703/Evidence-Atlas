# Research limits

| Preset | Seeds | Follow depth | Total URLs | Deadline |
| --- | ---: | ---: | ---: | ---: |
| Quick | 8 | 0 | 8 | 60 s |
| Standard | 20 | 1 | 20 | 120 s |
| Deep | 25 | 2 | 40 | 240 s |

Preview any collection first with `eatlas collect --dry-run` and the same options. The dry run exits 0, makes no DNS lookup or request, creates no folder, and lists each seed with its canonical `request_url` and whether policy allows it.

If a run was interrupted, use `eatlas collect --resume RUN --json`. Use `--scope seeds-only` when approval covers only the listed pages. Keep HTTPS and the default protections. Never treat an approximate match or bare anchor resolution as proof that a claim is supported.
