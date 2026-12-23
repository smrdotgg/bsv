#!/usr/bin/env python3
"""Puts benchmark results in bench/results, in charts and in the README.

usage: bench/report.py [DIR]

DIR has the artifacts of a run of the Benchmark workflow: gh run download ID -D DIR/any
A second one there, with a scale of 4 on linux-x64, is for the column with more data.
Without it, the results that are there already are used again.
"""
import glob
import html
import json
import os
import sys

from bench import CASES

HERE = os.path.dirname(os.path.abspath(__file__))
README = os.path.join(HERE, "..", "README.md")
RESULTS = os.path.join(HERE, "results")
MACHINES = {"linux-x64": "Linux x64", "linux-x64-large": "Linux x64, 4 times the data", "linux-arm64": "Linux arm64", "macos-arm64": "macOS arm64"}
# Which machine the chart and the long table are about.
MAIN = "linux-x64"
SHOWN = ["Count records", "Count records with quotes", "Select two columns", "Select from quoted text", "Commas to tabs", "Search a column", "Frequencies of one column",
         "Frequencies of all columns", "Statistics", "Statistics, all of them", "Sort by text", "Sort by number", "Join with a small table", "Join two large tables"]
# The columns of the long table: heading and programs, of which the faster one counts.
COLUMNS = [("xsv", ["xsv", "xsv, index"]), ("dsv", ["dsv", "dsv, index"]), ("qsv", ["qsv", "qsv joinp"]), ("qsv, index", ["qsv, index"]), ("xan", ["xan"]), ("zsv", ["zsv"]),
           ("csvtk", ["csvtk"]), ("wc, cut, tr", ["wc", "cut", "tr"])]
# Colors: surface, text, lesser text, line, the others, bsv.
MODES = {"light": ("#ffffff", "#191919", "#666666", "#e6e6e6", "#b3b3b3", "#257de0"),
         "dark": ("#0d1117", "#efefef", "#9c9c9c", "#2b3038", "#6b6b6b", "#338ced")}
SANS = "-apple-system, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"


def gather(folder):
    """Puts the parts that ran on each kind of machine together."""
    for name in MACHINES:
        cases = {}
        runner, large = name.removesuffix("-large"), name.endswith("-large")
        for path in glob.glob(os.path.join(folder, "**", f"bench-{runner}-*.json"), recursive=True):
            part = json.load(open(path))
            if (part["scale"] > 1) != large: continue
            for c in part["cases"]: cases[c["name"]] = {**c, "machine": part["machine"], "scale": part["scale"]}
        if not cases: continue
        missing = [c[0] for c in CASES if c[0] not in cases]
        if missing: sys.exit(f"{name} lacks {', '.join(missing)}")
        with open(os.path.join(RESULTS, name + ".json"), "w") as f: json.dump([cases[c[0]] for c in CASES], f, indent=1)


def wall(case, program):
    x = case["tools"].get(program)
    return x["wall"] if isinstance(x, dict) else None


def next_best(case):
    """The fastest of the others and how many times as long as bsv it takes."""
    t, x = min(((t, x["wall"]) for t, x in case["tools"].items() if t != "bsv" and isinstance(x, dict)), key=lambda e: e[1])
    return t, x / wall(case, "bsv")


def times(x):
    return f"{x:.0f}×" if x >= 9.95 else f"{x:.1f}×" if x >= 1.995 else f"{x:.2f}×"


def seconds(x): return f"{x:.2f} s" if x >= 0.0995 else f"{x * 1000:.0f} ms"


def bar(x, y, w, h, color):
    """Square where it starts, round where it ends."""
    r = min(4, w / 2, h / 2)
    return f'<path d="M{x} {y}h{w - r:.1f}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}h-{w - r:.1f}z" fill="{color}"/>'


def chart(cases, mode):
    surface, ink, soft, line, gray, blue = MODES[mode]
    left, top, row, width = 300, 56, 46, 860
    # How many times as fast as xsv without an index.
    rows = [(c["name"], c["commands"]["xsv"], wall(c, "xsv") / wall(c, "bsv"), next_best(c)) for c in cases]
    span = width - left - 130
    most = max(r[2] for r in rows)
    height = top + row * len(rows)
    text = lambda x, y, s, color=ink, size=13, extra="": f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" {extra}>{html.escape(s)}</text>'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{SANS}" role="img" '
           f'aria-label="How many times as fast as xsv bsv and the next fastest program are, for {len(rows)} tasks">', f'<rect width="{width}" height="{height}" fill="{surface}"/>']
    for x, color, name in ((left, blue, "bsv"), (left + 64, gray, "the fastest of the others")):
        out += [f'<rect x="{x}" y="19" width="12" height="12" rx="3" fill="{color}"/>', text(x + 18, 30, name)]
    for i, (name, command, speed, (other, behind)) in enumerate(rows):
        y = top + i * row
        words = " ".join(w for w in command.replace("\t", "'\\t'").split(" ") if not w.startswith("{"))
        out += [text(8, y + 11, name, ink, 14, 'font-weight="600"'), text(8, y + 28, words, soft, 11.5, f'font-family="{MONO}"')]
        for dy, color, x, label in ((0, blue, speed, times(speed)), (15, gray, speed / behind, f"{times(speed / behind)} {other}")):
            w = max(x / most * span, 3)
            out += [bar(left, y + dy, w, 13, color), text(f"{left + w + 6:.1f}", y + dy + 10.5, label, ink if dy == 0 else soft, 12 if dy == 0 else 11.5, 'font-weight="600"' if dy == 0 else "")]
    out.append(f'<line x1="{left - 0.5}" x2="{left - 0.5}" y1="{top - 8}" y2="{height - 10}" stroke="{line}"/>')
    return "\n".join(out + ["</svg>", ""])


def fill(text, name, lines):
    """Replaces what is between two comments in the README."""
    begin, end = f"<!-- {name}: bench/report.py -->", f"<!-- end of {name} -->"
    head, rest = text.split(begin)
    return head + begin + "\n\n" + "\n".join(lines) + "\n\n" + end + rest.split(end)[1]


def main():
    if len(sys.argv) > 1: gather(sys.argv[1])
    results = {m: json.load(open(os.path.join(RESULTS, m + ".json"))) for m in MACHINES}
    cases = results[MAIN]
    for mode in MODES:
        with open(os.path.join(RESULTS, f"chart-{mode}.svg"), "w") as f: f.write(chart([c for n in SHOWN for c in cases if c["name"] == n], mode))
    lines = ["| | bsv | " + " | ".join(h for h, _ in COLUMNS) + " |", "|---|" + "---:|" * (len(COLUMNS) + 1)]
    for c in cases:
        cells = []
        for _, programs in COLUMNS:
            got = [x for x in (wall(c, p) for p in programs) if x]
            tried = any(p in c["tools"] for p in programs)
            cells.append(times(min(got) / wall(c, "bsv")) if got else "✗" if tried else "")
        lines.append(f"| {c['name']} | {seconds(wall(c, 'bsv'))} | " + " | ".join(cells) + " |")
    text = fill(open(README).read(), "programs", lines)
    lines = ["| | " + " | ".join(MACHINES.values()) + " |", "|---|" + "---|" * len(MACHINES)]
    for i, c in enumerate(cases):
        lines.append(f"| {c['name']} | " + " | ".join(f"{times(x)} {t}" for t, x in (next_best(results[m][i]) for m in MACHINES)) + " |")
    text = fill(text, "machines", lines)
    with open(README, "w") as f: f.write(text)


main()
