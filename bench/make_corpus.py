"""Generate the synthetic benchmark corpus and its labels.

Every page is original, synthetic text. The generator knows which text is main
content and which is page chrome, so the labels are exact for these pages.
They say nothing about how the tool does on real sites. Run
`python bench/make_corpus.py` to rewrite `bench/corpus/`. A test fails when the
committed files differ from this output.
"""

from __future__ import annotations

import html
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

CORPUS = Path(__file__).resolve().parent / "corpus"
COUNT = 11
SCHEMA = "bench-labels/1"


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def page(title: str, body: str) -> str:
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        f"<title>{esc(title)}</title></head>\n"
        f"<body>\n{body}\n</body></html>\n"
    )


def items(tag: str, texts: Sequence[str]) -> str:
    return "".join(
        f'<{tag}><a href="https://example.invalid/{n}">{esc(t)}</a></{tag}>'
        for n, t in enumerate(texts)
    )


def shell(
    index: int,
    site: str,
    main: str,
    related: Sequence[str],
    extra: Sequence[tuple[str, str]] = (),
) -> tuple[str, list[str]]:
    """Wrap main content in page chrome. Return the body and the chrome strings."""
    skip = "Skip to main content"
    nav = [
        f"{site} latest reports",
        f"{site} field guides",
        f"Contact the {site} editors",
    ]
    cookie = f"{site} uses cookies to personalize your visit. Accept all cookies."
    news = f"Subscribe to the {site} newsletter for weekly updates."
    footer = [
        f"\u00a9 2026 {site}. All rights reserved.",
        "Privacy policy and terms of use",
    ]
    chrome = [skip, *nav, cookie, news, *footer]
    # Every third page uses plain divs instead of landmark elements.
    semantic = index % 3 != 2

    wrapped = 0

    def wrap(tag: str, inner: str) -> str:
        """Landmark element, or a div with an opaque class that hints at nothing."""
        nonlocal wrapped
        wrapped += 1
        if semantic:
            return f"<{tag}>{inner}</{tag}>"
        return f'<div class="c{wrapped}">{inner}</div>'

    cookie_class = "cookie" if semantic else "c0"
    parts = [f'<a class="skip" href="#main">{esc(skip)}</a>']
    parts.append(
        f'<div class="{cookie_class}"><p>{esc(cookie)}</p><button>OK</button></div>'
    )
    parts.append(wrap("header", wrap("nav", f"<ul>{items('li', nav)}</ul>")))
    for tag, text in extra:
        parts.append(wrap(tag, f"<p>{esc(text)}</p>"))
        chrome.append(text)
    if semantic:
        parts.append(f'<main id="main">{main}</main>')
    else:
        parts.append(f'<div id="main">{main}</div>')
    if index % 2 == 0 and related:
        heading = f"Related stories from {site}"
        inner = f"<h2>{esc(heading)}</h2><ul>{items('li', related)}</ul>"
        parts.append(wrap("aside", inner))
        chrome += [heading, *related]
    parts.append(f'<section class="signup"><p>{esc(news)}</p></section>')
    link = f'<a href="https://example.invalid/privacy">{esc(footer[1])}</a>'
    parts.append(wrap("footer", f"<p>{esc(footer[0])}</p><p>{link}</p>"))
    return "\n".join(parts), chrome


# --- articles ---------------------------------------------------------------

ARTICLES = [
    (
        "Marsh Ledger",
        "Heron counts rise along the estuary",
        "estuary hide",
        "grey herons",
        "spring",
        "flock size",
        "birds",
        "the rise follows a mild winter",
        "double counting",
    ),
    (
        "Ridge Report",
        "Alpine meadows bloom earlier each year",
        "upper meadow",
        "flowering plants",
        "early summer",
        "bloom density",
        "plants per square metre",
        "snow melted two weeks sooner",
        "uneven plot sizes",
    ),
    (
        "Delta Dispatch",
        "Sediment cores show a slower river",
        "delta cores",
        "sediment layers",
        "autumn",
        "layer thickness",
        "millimetres",
        "upstream dams hold back silt",
        "cracked samples",
    ),
    (
        "Orchard Weekly",
        "Pollinator visits track the cold snap",
        "old orchard",
        "bee visits",
        "late winter",
        "visit rate",
        "visits per hour",
        "a cold snap delayed the first blossoms",
        "observer fatigue",
    ),
    (
        "Tide Journal",
        "Mussel beds recover after the storm",
        "rocky shore",
        "mussel clusters",
        "summer",
        "cluster width",
        "centimetres",
        "storm debris was cleared by volunteers",
        "tide timing",
    ),
    (
        "Canopy Post",
        "Fungal fruiting shifts with rainfall",
        "beech wood",
        "fruiting bodies",
        "autumn",
        "cap diameter",
        "millimetres",
        "rain arrived in two heavy bursts",
        "misidentified species",
    ),
    (
        "Prairie Notes",
        "Burrow counts steady after fire",
        "burned prairie",
        "active burrows",
        "spring",
        "burrow density",
        "burrows per hectare",
        "the fire cleared dense thatch",
        "observer bias",
    ),
    (
        "Harbor Gazette",
        "Seagrass edges creep toward deeper water",
        "harbor flats",
        "seagrass shoots",
        "summer",
        "edge position",
        "metres",
        "water clarity improved after dredging stopped",
        "boat traffic",
    ),
    (
        "Lantern Review",
        "Night surveys find more moths than expected",
        "hedgerow trail",
        "moth species",
        "late summer",
        "trap yield",
        "moths per night",
        "warm nights lasted longer than usual",
        "lamp placement",
    ),
    (
        "Basin Bulletin",
        "Wells recover slowly after the dry year",
        "valley wells",
        "monitoring wells",
        "winter",
        "water depth",
        "metres below ground",
        "recharge came later than forecast",
        "pump interference",
    ),
    (
        "Cairn Courier",
        "Lichen growth marks a cleaner valley",
        "stone wall",
        "lichen patches",
        "autumn",
        "patch width",
        "millimetres",
        "air quality improved after the quarry closed",
        "weathered stone",
    ),
]


def article(index: int) -> tuple[str, dict]:
    site, title, loc, things, season, measure, unit, finding, confound = ARTICLES[index]
    n1, n2, n3, n4 = 40 + 7 * index, 6 + index, 12 + 3 * index, 3 + index % 5
    v1, d1, m1 = 18 + 2 * index, 3 + index % 4, 35 + 5 * index
    next_season = ("autumn", "winter", "spring", "summer")[index % 4]
    heads = ("How the count worked", "What happens next")
    paragraphs = [
        f"Observers at the {loc} reported {n1} {things} during the {season} survey, and the median {measure} reached {v1} {unit}. That figure is {d1} {unit} above the value logged a year earlier.",
        f"Volunteers repeated the count on {n2} separate mornings so that {confound} would not distort the totals. Each visit followed the same route and lasted {m1} minutes.",
        f"Analysts attribute the change to a simple cause: {finding}. They caution that {n3} sites is a small sample and that the pattern may not hold elsewhere.",
        f"Records from the {loc} are stored in a shared notebook, and the {measure} column was checked by two people before publication. Disagreements were settled by returning to the field.",
        f"The next survey is planned for the {next_season} season. Organizers expect to add {n4} new observation points and to publish the full {measure} table for every {things} category.",
    ]
    main = (
        f"<article><h1>{esc(title)}</h1>"
        f"<p>{esc(paragraphs[0])}</p><p>{esc(paragraphs[1])}</p>"
        f"<h2>{esc(heads[0])}</h2><p>{esc(paragraphs[2])}</p><p>{esc(paragraphs[3])}</p>"
        f"<h2>{esc(heads[1])}</h2><p>{esc(paragraphs[4])}</p></article>"
    )
    related = [
        f"{things.capitalize()} notes from {loc} {n1 + 1}",
        f"A field guide to {confound} {n2 + 1}",
    ]
    body, chrome = shell(index, site, main, related)
    must = [
        title,
        paragraphs[0],
        paragraphs[1],
        heads[0],
        paragraphs[2],
        paragraphs[3],
        heads[1],
        paragraphs[4],
    ]
    return page(title, body), {"must_recall": must, "boilerplate": chrome, "tables": []}


# --- documentation pages ----------------------------------------------------

DOCS = [
    (
        "quillcheck",
        "Check a manuscript folder",
        "lints plain-text manuscripts for style slips",
        "--strict",
        "fail the run on any warning",
        "--ignore-list",
        "skip words listed in a file",
        "--format",
        "choose text or json output",
        "the report is empty",
        "confirm the folder holds .txt files",
    ),
    (
        "tarnbuild",
        "Build a static site",
        "turns a folder of notes into a small website",
        "--clean",
        "remove old output first",
        "--base-path",
        "set the path prefix for links",
        "--drafts",
        "include draft pages",
        "links point to the wrong place",
        "check the base path setting",
    ),
    (
        "fennel-sync",
        "Sync two folders",
        "copies changes between two folders in both directions",
        "--dry-run",
        "list changes without applying them",
        "--delete",
        "remove files missing from the source",
        "--exclude",
        "skip files that match a pattern",
        "a file is copied twice",
        "inspect the exclude patterns",
    ),
    (
        "loomtest",
        "Run a test suite",
        "runs small test files and prints a summary",
        "--workers",
        "set the number of parallel workers",
        "--seed",
        "fix the random seed",
        "--tag",
        "run only tests with this tag",
        "tests pass alone but fail together",
        "run with one worker to isolate state",
    ),
    (
        "cobaltlog",
        "Read structured logs",
        "filters and summarizes structured log files",
        "--since",
        "show entries after a time",
        "--level",
        "show one severity level",
        "--group",
        "group entries by a field",
        "timestamps look shifted",
        "confirm the log time zone",
    ),
    (
        "ivyrelay",
        "Forward local messages",
        "relays messages between local services",
        "--port",
        "choose the listening port",
        "--buffer",
        "set the queue length",
        "--retry",
        "set how often to resend",
        "messages arrive late",
        "raise the buffer length",
    ),
    (
        "mosswatch",
        "Watch files for changes",
        "runs a command whenever a file changes",
        "--debounce",
        "wait before running again",
        "--glob",
        "choose which files to watch",
        "--clear",
        "clear the screen between runs",
        "the command runs twice",
        "increase the debounce delay",
    ),
    (
        "pebblepack",
        "Package a release",
        "bundles files into a single archive",
        "--level",
        "set the compression level",
        "--manifest",
        "write a list of included files",
        "--sign",
        "attach a signature file",
        "the archive is too large",
        "exclude build caches",
    ),
    (
        "saltgrid",
        "Plan a batch job",
        "plans batch jobs across a small cluster",
        "--nodes",
        "set how many nodes to use",
        "--queue",
        "pick the job queue",
        "--timeout",
        "stop jobs that run too long",
        "jobs wait in the queue",
        "reduce the node request",
    ),
    (
        "thistlenote",
        "Search a note archive",
        "indexes and searches a folder of notes",
        "--index",
        "choose where the index is stored",
        "--fuzzy",
        "allow small spelling differences",
        "--limit",
        "cap the number of results",
        "results look stale",
        "rebuild the index",
    ),
    (
        "umberfetch",
        "Download a dataset",
        "downloads files listed in a plan file",
        "--plan",
        "name the plan file",
        "--parallel",
        "set how many downloads run at once",
        "--verify",
        "check each file after download",
        "a download stops halfway",
        "rerun with the same plan",
    ),
]


def doc(index: int) -> tuple[str, dict]:
    (tool, task, does, f1, d1, f2, d2, f3, d3, symptom, remedy) = DOCS[index]
    version = f"{2 + index % 3}.{index}"
    h1 = f"{tool}: {task}"
    intro = f"{tool} {does}. This page explains how to {task[0].lower()}{task[1:]} and what to check when something goes wrong."
    install = f"Install {tool} with the package manager of your choice, then confirm the version before you continue."
    code = [f"{tool} --version", f"{tool} init --workspace demo{index + 1}"]
    configure = f"Set options in the {tool}.toml file or pass them on the command line. The following options are the most common ones."
    options = [f"{f1} {d1}.", f"{f2} {d2}.", f"{f3} {d3}."]
    trouble = f"If {symptom}, {remedy} before you try again."
    note = f"Note: {tool} never changes files outside the workspace folder."
    heads = ("Install", "Configure", "Troubleshooting")
    main = (
        f"<article><h1>{esc(h1)}</h1><p>{esc(intro)}</p>"
        f"<h2>{heads[0]}</h2><p>{esc(install)}</p><pre><code>{esc(code[0])}\n{esc(code[1])}</code></pre>"
        f"<h2>{heads[1]}</h2><p>{esc(configure)}</p><ul>"
        + "".join(
            f"<li><code>{esc(o.split(' ', 1)[0])}</code> {esc(o.split(' ', 1)[1])}</li>"
            for o in options
        )
        + f"</ul><h2>{heads[2]}</h2><p>{esc(trouble)}</p><blockquote><p>{esc(note)}</p></blockquote></article>"
    )
    sidebar = [
        f"Getting started with {tool}",
        f"{tool} API reference",
        f"{tool} release notes",
        f"Migrating to {tool} {version}",
    ]
    extra = [
        ("nav", f"Docs / {tool} / Guides"),
        ("aside", f"Version {version} (latest)"),
    ]
    # The sidebar is the only link list on docs pages: no related-stories aside
    # repeats it, and its links are labeled on every page.
    body, chrome = shell(index, tool, main, (), extra)
    chrome += [
        f"{tool} documentation sidebar",
        *sidebar,
        "Edit this page",
        "Was this page helpful? Yes No",
    ]
    sidebar_html = (
        f'<nav class="sidebar"><p>{tool} documentation sidebar</p><ul>{items("li", sidebar)}</ul></nav>'
        '<p class="meta">Edit this page</p><p class="vote">Was this page helpful? Yes No</p>'
    )
    marker = '<main id="main">' if '<main id="main">' in body else '<div id="main"'
    body = body.replace(marker, sidebar_html + "\n" + marker, 1)
    must = [
        h1,
        intro,
        heads[0],
        install,
        *code,
        heads[1],
        configure,
        *options,
        heads[2],
        trouble,
        note,
    ]
    return page(h1, body), {"must_recall": must, "boilerplate": chrome, "tables": []}


# --- tables -----------------------------------------------------------------

Cell = tuple[str, int, int, bool]  # text, rowspan, colspan, header
TABLES = [
    (
        "Pond temperature log",
        "pond temperature",
        ("Station", "Morning", "Noon", "Evening"),
        ("Reed edge", "Open water", "Culvert", "Spring inlet", "Shaded bank"),
    ),
    (
        "Seed germination trial",
        "seed germination",
        ("Tray", "Day 3", "Day 6", "Day 9"),
        ("Clay mix", "Sand mix", "Peat mix", "Loam mix", "Bark mix"),
    ),
    (
        "Trail counter totals",
        "trail counter",
        ("Trail", "Weekday", "Weekend", "Holiday"),
        ("Ridge loop", "Mill path", "Lake shore", "Pine walk", "Quarry steps"),
    ),
    (
        "Rain gauge summary",
        "rain gauge",
        ("Gauge", "Week 1", "Week 2", "Week 3"),
        ("North roof", "School yard", "Orchard", "Hill farm", "Depot"),
    ),
    (
        "Soil sample moisture",
        "soil moisture",
        ("Sample", "Top layer", "Middle", "Deep"),
        ("Plot A", "Plot B", "Plot C", "Plot D", "Plot E"),
    ),
    (
        "Library loan counts",
        "loan count",
        ("Branch", "Books", "Journals", "Maps"),
        ("Central", "Harbor", "Hillside", "Mill Road", "Riverside"),
    ),
    (
        "Bird ring recoveries",
        "ring recovery",
        ("Site", "Spring", "Summer", "Autumn"),
        ("Marsh hide", "Lighthouse", "Pine belt", "Salt flats", "Dune slack"),
    ),
    (
        "Bridge load readings",
        "load reading",
        ("Span", "Dawn", "Midday", "Dusk"),
        ("East span", "Centre span", "West span", "Approach", "Footway"),
    ),
    (
        "Water filter trials",
        "filter trial",
        ("Filter", "Run 1", "Run 2", "Run 3"),
        ("Ceramic", "Sand bed", "Carbon", "Cloth", "Membrane"),
    ),
    (
        "Greenhouse humidity",
        "humidity",
        ("Bay", "Early", "Mid", "Late"),
        ("Bay one", "Bay two", "Bay three", "Bay four", "Bay five"),
    ),
    (
        "Market stall takings",
        "stall takings",
        ("Stall", "Friday", "Saturday", "Sunday"),
        ("Bread", "Cheese", "Honey", "Plants", "Pottery"),
    ),
]
SPANNING = {1, 3, 5, 7, 9}


def place(rows: Sequence[Sequence[Cell]]) -> list[tuple[int, int, int, int, bool, str]]:
    """Assign grid positions with the HTML table model (row spans occupy later rows)."""
    taken: set[tuple[int, int]] = set()
    placed = []
    for r, row in enumerate(rows, 1):
        c = 1
        for text, rowspan, colspan, header in row:
            while (r, c) in taken:
                c += 1
            placed.append((r, c, rowspan, colspan, header, text))
            taken.update(
                (r + dr, c + dc) for dr in range(rowspan) for dc in range(colspan)
            )
            c += colspan
    return placed


def number(index: int, row: int, col: int) -> str:
    return f"{(index + 3) * (row + 2) * (col + 1) / 2:.1f}"


def table_rows(index: int) -> list[list[Cell]]:
    _, _, head, labels = TABLES[index]
    if index not in SPANNING:
        rows: list[list[Cell]] = [[(h, 1, 1, True) for h in head]]
        for r, label in enumerate(labels):
            rows.append(
                [(label, 1, 1, False)]
                + [(number(index, r, c), 1, 1, False) for c in range(1, 4)]
            )
        return rows
    variant = sorted(SPANNING).index(index) % 3
    if variant == 0:  # grouped column header
        rows = [
            [
                (head[0], 2, 1, True),
                (f"{head[1]} to {head[3]}", 1, 2, True),
                ("Mean", 2, 1, True),
            ],
            [(head[1], 1, 1, True), (head[3], 1, 1, True)],
        ]
        for r, label in enumerate(labels[:4]):
            a, b = number(index, r, 1), number(index, r, 2)
            rows.append(
                [
                    (label, 1, 1, False),
                    (a, 1, 1, False),
                    (b, 1, 1, False),
                    (number(index, r, 3), 1, 1, False),
                ]
            )
        return rows
    if variant == 1:  # row groups
        rows = [
            [
                ("Group", 1, 1, True),
                (head[0], 1, 1, True),
                (head[1], 1, 1, True),
                (head[2], 1, 1, True),
            ]
        ]
        for g, group in enumerate(("North", "South")):
            for k in range(2):
                r = g * 2 + k
                lead = [(f"{group} block", 2, 1, True)] if k == 0 else []
                rows.append(
                    lead
                    + [
                        (labels[r], 1, 1, False),
                        (number(index, r, 1), 1, 1, False),
                        (number(index, r, 2), 1, 1, False),
                    ]
                )
        return rows
    rows = [[(h, 1, 1, True) for h in head]]  # variant 2: wide note cell
    for r, label in enumerate(labels[:3]):
        rows.append(
            [(label, 1, 1, False)]
            + [(number(index, r, c), 1, 1, False) for c in range(1, 4)]
        )
    rows.append(
        [
            ("Remark", 1, 1, True),
            (f"No reading was taken for {labels[3].lower()}", 1, 3, False),
        ]
    )
    return rows


def table_page(index: int) -> tuple[str, dict]:
    title, thing, _, _ = TABLES[index]
    site = f"{title.split()[0]} Data Desk"
    intro = f"The table below lists the {thing} figures collected by volunteers over one season. Each row covers a single location and each column a separate visit."
    note = f"All {thing} values were entered by hand and checked against the field sheets before this page was published."
    rows = table_rows(index)
    golden = place(rows)
    out = []
    for row in rows:
        cells = "".join(
            f"<{'th' if h else 'td'}"
            + (f' rowspan="{rs}"' if rs > 1 else "")
            + (f' colspan="{cs}"' if cs > 1 else "")
            + f">{esc(text)}</{'th' if h else 'td'}>"
            for text, rs, cs, h in row
        )
        out.append(f"<tr>{cells}</tr>")
    table = f"<table><caption>{esc(title)}</caption>{''.join(out)}</table>"
    main = f"<article><h1>{esc(title)}</h1><p>{esc(intro)}</p>{table}<p>{esc(note)}</p></article>"
    extra = [("aside", f"Download the full {thing} dataset as CSV")]
    related = [
        f"More {thing} tables {index + 1}",
        f"How we check {thing} data {index + 1}",
    ]
    body, chrome = shell(index, site, main, related, extra)
    label = {
        "must_recall": [title, intro, note],
        "boilerplate": chrome,
        "tables": [[list(cell) for cell in golden]],
    }
    return page(title, body), label


# --- cards ------------------------------------------------------------------

ORGS = [
    "Kestrel Works",
    "Alder Studio",
    "Birch Labs",
    "Cedar Co-op",
    "Dune Trading",
    "Elm Cooperative",
    "Fig Press",
    "Grove Supply",
    "Heath Mills",
    "Iris Makers",
    "Juniper Shop",
]
ROLES = [
    "Field assistant",
    "Data clerk",
    "Workshop lead",
    "Print designer",
    "Seed packer",
    "Route planner",
]
CITIES = [
    "Pune",
    "Leeds",
    "Porto",
    "Osaka",
    "Quito",
    "Tartu",
    "Gdansk",
    "Lyon",
    "Perth",
    "Accra",
    "Split",
]
TASKS = [
    "label sample boxes",
    "check delivery lists",
    "write short field reports",
    "repair shared tools",
    "update the stock sheet",
    "welcome visiting groups",
]
SKILLS = [
    "spreadsheets",
    "careful note taking",
    "basic carpentry",
    "map reading",
    "first aid",
    "customer service",
]
TERMS = [
    "Full time",
    "Part time",
    "Seasonal",
    "Contract",
    "Weekend only",
    "Flexible hours",
]


def cards(index: int) -> tuple[str, dict]:
    org = ORGS[index]
    heading = f"Open positions at {org}"
    must = [heading]
    blocks = []
    for c in range(6):
        title = f"{ROLES[c]} {ORGS[index].split()[0]}-{index + 1}{c + 1}"
        meta = f"{CITIES[(index + c) % 11]} \u00b7 {TERMS[(index + 2 * c) % 6]}"
        desc = f"You will {TASKS[(index + c) % 6]} and {TASKS[(index + c + 3) % 6]} with a small team in {CITIES[(index + c) % 11]}. Experience with {SKILLS[(index + 2 * c) % 6]} is helpful but not required."
        must += [title, meta, desc]
        blocks.append(
            f'<li class="card"><h2>{esc(title)}</h2><p class="meta">{esc(meta)}</p>'
            f'<p>{esc(desc)}</p><a class="btn" href="https://example.invalid/apply/{index}/{c}">Apply now</a>'
            "<button>Save for later</button></li>"
        )
    ui = ["Filter results", "Sort by relevance", "Apply now", "Save for later"]
    controls = (
        '<div class="controls"><p>Filter results</p><p>Sort by relevance</p></div>'
    )
    main = f'<section><h1>{esc(heading)}</h1>{controls}<ul class="cards">{"".join(blocks)}</ul></section>'
    related = [f"Jobs similar to these {index + 1}", f"Employer profile for {org}"]
    body, chrome = shell(index, org, main, related)
    return page(heading, body), {
        "must_recall": must,
        "boilerplate": chrome + ui,
        "tables": [],
    }


BUILDERS = (("article", article), ("docs", doc), ("table", table_page), ("card", cards))


def generate() -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    entries = []
    for kind, build in BUILDERS:
        for index in range(COUNT):
            name = f"{kind}-{index + 1:02d}.html"
            text, label = build(index)
            files[name] = text.encode("utf-8")
            label["boilerplate"] = list(dict.fromkeys(label["boilerplate"]))
            entries.append({"file": name, "kind": kind, **label})
    entries.sort(key=lambda item: item["file"])
    labels = {"schema": SCHEMA, "fixtures": entries}
    files["labels.json"] = (
        json.dumps(labels, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    return files


def main() -> int:
    files = generate()
    CORPUS.mkdir(parents=True, exist_ok=True)
    for stale in CORPUS.glob("*.html"):
        if stale.name not in files:
            stale.unlink()
    for name, data in files.items():
        target = CORPUS / name
        temporary = target.with_name(f".{name}.tmp")
        temporary.write_bytes(data)
        os.replace(temporary, target)
    print(f"wrote {len(files)} files to {CORPUS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
