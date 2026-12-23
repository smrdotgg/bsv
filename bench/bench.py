#!/usr/bin/env python3
"""Times bsv against xsv, and other programs that do the same.

usage: bench/bench.py BSV --rivals DIR [--runs N] [--scale X] [--only TEXT]... [--tools A,B] [--part I/N] [--json FILE]

DIR is what rivals.sh makes. Programs take turns, output goes to /dev/null, and inputs are in the
page cache. bsv first has to print the same bytes as xsv. The figures are medians.

"xsv, index", "dsv, index" and "qsv, index" have an index of the input, which they need to use more
than one core. Making it isn't timed. bsv never gets one. dsv is a fork of xsv with the same commands. xan's help says to put the smaller table first in a join,
so it does.
"""
import argparse
import hashlib
import json
import os
import platform
import random
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
LIMIT = 150

# What it shows, inputs, whether xsv's output is always the same, and how each program is told.
# {0} is the first input and {1} the second.
CASES = [
    ("Count records", ["orders"], True, {
        "xsv": "count {0}", "qsv": "count {0}", "xan": "count -p {0}", "zsv": "count --parser fast --parallel {0}", "csvtk": "nrow {0}", "wc": "-l {0}"}),
    ("Count records with quotes", ["reviews"], True, {
        "xsv": "count {0}", "qsv": "count {0}", "xan": "count -p {0}", "zsv": "count --parser fast --parallel {0}", "csvtk": "nrow {0}"}),
    ("Select two columns", ["orders"], True, {
        "xsv": "select city,amount {0}", "qsv": "select city,amount {0}", "xan": "select city,amount {0}", "zsv": "select --parser fast -W --parallel {0} -- city amount",
        "csvtk": "cut -f city,amount {0}", "cut": "-d, -f5,8 {0}"}),
    ("Reorder all columns", ["orders"], True, {
        "xsv": "select 12-1 {0}", "qsv": "select 12-1 {0}", "xan": "select 11:0 {0}", "csvtk": "cut -f 12,11,10,9,8,7,6,5,4,3,2,1 {0}"}),
    ("Select from quoted text", ["reviews"], True, {
        "xsv": "select id,text {0}", "qsv": "select id,text {0}", "xan": "select id,text {0}", "zsv": "select --parser fast -W --parallel {0} -- id text", "csvtk": "cut -f id,text {0}"}),
    ("Commas to tabs", ["orders"], True, {
        "xsv": "fmt -t \t {0}", "qsv": "fmt -t \t {0}", "xan": "fmt -t \t {0}", "zsv": "2tsv --parser fast {0}", "csvtk": "csv2tab {0}", "tr": ", \t"}),
    ("Search a column", ["orders"], True, {
        "xsv": "search -s city ^San {0}", "qsv": "search -s city ^San {0}", "qsv, index": "search -s city ^San {0}", "xan": "search -p -s city -r ^San {0}", "csvtk": "grep -f city -r -p ^San {0}"}),
    ("Search everywhere", ["reviews"], True, {
        "xsv": "search refund {0}", "qsv": "search refund {0}", "qsv, index": "search refund {0}", "xan": "search -p refund {0}", "zsv": "select --parser fast -W --parallel -s refund {0}"}),
    ("Frequencies of one column", ["orders"], True, {
        "xsv": "frequency -s city {0}", "xsv, index": "frequency -s city {0}", "qsv": "frequency -s city {0}", "qsv, index": "frequency -s city {0}", "xan": "freq -p -s city {0}", "csvtk": "freq -f city -nr {0}"}),
    ("Frequencies of all columns", ["orders"], False, {
        "xsv": "frequency {0}", "xsv, index": "frequency {0}", "qsv": "frequency {0}", "qsv, index": "frequency {0}", "xan": "freq -p {0}"}),
    ("Statistics", ["orders"], True, {
        "xsv": "stats {0}", "xsv, index": "stats {0}", "qsv": "stats --force -c 0 {0}", "qsv, index": "stats --force -c 0 {0}", "xan": "stats -p {0}"}),
    ("Statistics, all of them", ["orders"], False, {
        "xsv": "stats --everything {0}", "xsv, index": "stats --everything {0}", "qsv": "stats --everything --force -c 0 {0}", "qsv, index": "stats --everything --force -c 0 {0}", "xan": "stats -A -p {0}"}),
    ("Sort by text", ["orders"], True, {
        "xsv": "sort -s city,name {0}", "qsv": "sort -s city,name {0}", "xan": "sort -p -s city,name {0}", "csvtk": "sort -k city -k name {0}"}),
    ("Sort by number", ["orders"], True, {
        "xsv": "sort -N -R -s amount {0}", "qsv": "sort -N -R -s amount {0}", "xan": "sort -p -N -R -s amount {0}", "csvtk": "sort -k amount:nr {0}"}),
    ("Join with a small table", ["orders", "customers"], True, {
        "xsv": "join customer {0} id {1}", "qsv": "join customer {0} id {1}", "qsv joinp": "joinp customer {0} id {1}", "xan": "join id {1} customer {0}", "csvtk": "join -f customer;id {0} {1}"}),
    ("Join two large tables", ["orders", "payments"], True, {
        "xsv": "join id {0} order {1}", "qsv": "join id {0} order {1}", "qsv joinp": "joinp id {0} order {1}", "xan": "join id {0} order {1}", "csvtk": "join -f id;order {0} {1}"}),
    ("Slice from the middle", ["orders"], True, {
        "xsv": "slice -s {half} -l 100000 {0}", "qsv": "slice -s {half} -l 100000 {0}", "xan": "slice -s {half} -l 100000 {0}"}),
    ("Align in a table", ["customers"], True, {
        "xsv": "table {0}", "qsv": "table {0}", "csvtk": "pretty {0}"}),
]
for *_, told in CASES: told.update({t.replace("xsv", "dsv"): line for t, line in told.items() if t.startswith("xsv")})


def words(r, n, low, high):
    return ["".join(r.choices("etaoinshrdlucmfwypvbgkjqxz", range(26, 0, -1), k=r.randint(low, high))) for _ in range(n)]


def names(r, n):
    first, last = [w.capitalize() for w in words(r, 2000, 3, 9)], [w.capitalize() for w in words(r, 5000, 4, 11)]
    return [f"{r.choice(first)} {r.choice(last)}" for _ in range(n)]


def cities(r):
    return [w.capitalize() for w in words(r, 3000, 4, 11)] + ["San " + w.capitalize() for w in words(r, 40, 4, 9)] + ["São Paulo", "Zürich", "New York", "Málaga"]


def columns(r, name, scale):
    """The names of the columns, and a function that makes values for some rows."""
    n = int(4e6 * scale)
    day = [f"20{y}-{m:02}-{d:02}" for y in range(15, 26) for m in range(1, 13) for d in range(1, 29)]
    if name == "orders":
        who, where = names(r, 200_000), cities(r)
        often = [1 / (i + 5) for i in range(len(where))]
        lands, kinds = words(r, 60, 5, 12), words(r, 40, 4, 12)
        money = [f"{r.lognormvariate(4, 1.2):.2f}" for _ in range(500_000)]
        notes = [""] * 20_000 + [" ".join(words(r, r.randint(1, 6), 2, 9)) for _ in range(30_000)]
        buyers = [str(1_000_000 + i) for i in range(n // 10)]
        some = lambda pool, k: r.choices(pool, k=k)
        return n, "id,date,customer,name,city,country,kind,amount,quantity,status,rating,note", lambda at, k: [
            map(str, range(at + 1, at + k + 1)), some(day, k), some(buyers, k), some(who, k), r.choices(where, often, k=k), some(lands, k), some(kinds, k), some(money, k),
            map(str, r.choices(range(1, 21), k=k)), some(["new", "paid", "shipped", "returned", "cancelled"], k), some(["1", "2.5", "3", "4", "4.5", "5", ""], k), some(notes, k)]
    if name == "customers":
        who, where = names(r, 200_000), cities(r)
        ids = [str(1_000_000 + i) for i in range(n // 10)]
        r.shuffle(ids)
        return len(ids), "id,name,email,city,since", lambda at, k: [
            ids[at:at + k], r.choices(who, k=k), [f"{w}@example.com" for w in words(r, k, 5, 12)], r.choices(where, k=k), r.choices(day, k=k)]
    if name == "payments":
        ids = list(map(str, range(1, n + 1)))
        r.shuffle(ids)
        return n, "payment,order,method,paid", lambda at, k: [
            map(str, range(at + 5_000_000, at + k + 5_000_000)), ids[at:at + k], r.choices(["card", "cash", "transfer", "voucher"], k=k), r.choices(day, k=k)]
    if name == "reviews":
        pool = words(r, 5000, 2, 10) + ["refund"]
        texts = []
        for _ in range(100_000):
            t = " ".join(r.choices(pool, k=r.randint(5, 60)))
            for mark in (", ", "\n", ' ""', '"" '):
                if r.random() < 0.6: t = t.replace(" ", mark, r.randint(1, 3))
            texts.append(f'"{t}"')
        who = [f'"{a.replace(" ", ", ")}"' for a in names(r, 100_000)]
        return n // 2, "id,author,stars,text,date", lambda at, k: [
            map(str, range(at + 1, at + k + 1)), r.choices(who, k=k), r.choices("12345", k=k), r.choices(texts, k=k), r.choices(day, k=k)]


def generate(name, scale, path):
    """Writes an input. The same on every machine."""
    r = random.Random(name)
    n, head, some = columns(r, name, scale)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(head + "\n")
        for at in range(0, n, 50_000):
            f.write("\n".join(map(",".join, zip(*some(at, min(50_000, n - at))))) + "\n")


def make(name, scale):
    path = os.path.join(DATA, "plain", f"{name}-{scale}.csv")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # In a process of its own: what this one holds would count towards what it runs.
        subprocess.run([sys.executable, __file__, "--generate", name, str(scale), path + ".new"], check=True)
        os.rename(path + ".new", path)
    return path


def indexed(path, tool, exe):
    """The same file in another folder, with this program's index next to it."""
    other = os.path.join(DATA, tool, os.path.basename(path))
    if not os.path.exists(other + ".idx"):
        os.makedirs(os.path.dirname(other), exist_ok=True)
        if os.path.exists(other): os.remove(other)
        os.link(path, other)
        subprocess.run([exe, "index", other], check=True, stdout=subprocess.DEVNULL)
    return other


def environment():
    # Nothing left over from an earlier run should help qsv.
    return {**os.environ, "LC_ALL": "C.UTF-8", "QSV_STATSCACHE_MODE": "none", "QSV_NO_UPDATE": "1"}


def watch(p, over, big):
    """Stops a program before it takes all memory, which would stop the whole machine."""
    most = 0.75 * os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    while not over.wait(0.2):
        try: own = re.search(r"RssAnon:\s*(\d+)", open(f"/proc/{p.pid}/status").read())
        except OSError: return
        if own and int(own.group(1)) * 1024 > most:
            big.set()
            p.kill()
            return


def run(command, source):
    """Wall seconds, CPU seconds and peak memory in bytes, or what went wrong."""
    with open(source or os.devnull, "rb") as stdin, open(os.devnull, "wb") as null:
        began = time.perf_counter()
        p = subprocess.Popen(command, env=environment(), stdin=stdin, stdout=null, stderr=null)
        timer = threading.Timer(LIMIT, p.kill)
        timer.start()
        over, big = threading.Event(), threading.Event()
        watcher = threading.Thread(target=watch, args=(p, over, big))
        watcher.start()
        _, status, use = os.wait4(p.pid, 0)
        wall = time.perf_counter() - began
        timer.cancel()
        over.set()
        watcher.join()
        p.returncode = os.waitstatus_to_exitcode(status)
    if big.is_set(): return "too big"
    if p.returncode: return "too slow" if wall >= LIMIT else "fails"
    return wall, use.ru_utime + use.ru_stime, use.ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def digest(command):
    h = hashlib.sha256()
    with subprocess.Popen(command, env=environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        while block := p.stdout.read(1 << 20): h.update(block)
    return h.hexdigest(), p.returncode


def compare(commands, runs):
    """Results by program. Slow ones get fewer turns."""
    taken = {t: [] for t in commands}
    for i in range(runs):
        # Whoever goes first changes, in case one run affects the next.
        for t in sorted(commands, reverse=i % 2):
            s = taken[t]
            if s and (isinstance(s[-1], str) or sum(x[0] for x in s) > 30): continue
            s.append(run(*commands[t]))
    out = {}
    for t, s in taken.items():
        bad = [x for x in s if isinstance(x, str)]
        out[t] = bad[0] if bad else {"wall": statistics.median(x[0] for x in s), "fastest": min(x[0] for x in s), "slowest": max(x[0] for x in s),
                                     "cpu": statistics.median(x[1] for x in s), "memory": max(x[2] for x in s), "runs": len(s)}
    return out


def machine():
    model = platform.processor() or platform.machine()
    try: model = re.search(r"model name\s*: (.*)", open("/proc/cpuinfo").read()).group(1)
    except (OSError, AttributeError):
        if sys.platform == "darwin": model = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
        else:
            out = subprocess.run(["lscpu"], capture_output=True, text=True).stdout
            if m := re.search(r"Model name:\s*(.*)", out): model = m.group(1)
    return {"cpu": model, "cores": os.cpu_count(), "memory": os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"), "system": f"{platform.system()} {platform.release()}"}


def main():
    if sys.argv[1:2] == ["--generate"]: return generate(sys.argv[2], float(sys.argv[3]), sys.argv[4])
    a = argparse.ArgumentParser()
    a.add_argument("bsv")
    a.add_argument("--rivals", required=True)
    a.add_argument("--runs", type=int, default=5)
    a.add_argument("--scale", type=float, default=1.0)
    a.add_argument("--only", action="append", default=[])
    a.add_argument("--tools")
    a.add_argument("--part", default="1/1")
    a.add_argument("--json")
    o = a.parse_args()
    programs = {"bsv": os.path.abspath(o.bsv), "wc": shutil.which("wc"), "cut": shutil.which("cut"), "tr": shutil.which("tr")}
    for t in ("xsv", "dsv", "qsv", "xan", "zsv", "csvtk"):
        path = os.path.join(os.path.abspath(o.rivals), t)
        if os.path.exists(path): programs[t] = path
    m = machine()
    print(f"{m['cpu']}, {m['cores']} cores, {m['memory'] / 2**30:.0f} GiB, {m['system']}", flush=True)
    out = {"machine": m, "scale": o.scale, "runs": o.runs, "cases": []}
    part, parts = map(int, o.part.split("/"))
    cases = [c for c in CASES if not o.only or any(x in c[0] for x in o.only)]
    lost = 0
    for name, inputs, steady, told in cases[part - 1::parts]:
        paths = [make(i, o.scale) for i in inputs]
        commands = {}
        for t, line in [("bsv", told["xsv"]), *told.items()]:
            program, _, more = t.partition(", ")
            program = program.split()[0]
            if program not in programs or (o.tools and t not in ("bsv", *o.tools.split(","))): continue
            files = [indexed(p, program, programs[program]) for p in paths] if more else paths
            words = [w.format(*files, half=int(2e6 * o.scale)) for w in line.split(" ")]
            commands[t] = ([programs[program], *words], paths[0] if program == "tr" else None)
        # Same words, same bytes.
        if steady and "xsv" in programs:
            mine, theirs = digest([programs["bsv"], *commands["bsv"][0][1:]]), digest([programs["xsv"], *commands["bsv"][0][1:]])
            if mine != theirs:
                print(f"DIFFERENT OUTPUT: {name}: {mine} {theirs}", flush=True)
                lost += 1
        got = compare(commands, o.runs)
        out["cases"].append({"name": name, "inputs": inputs, "bytes": sum(map(os.path.getsize, paths)), "commands": told, "tools": got})
        mine = got["bsv"]
        if isinstance(mine, str):
            print(f"{name}: bsv {mine}", flush=True)
            lost += 1
            continue
        print(f"\n{name}  ({' + '.join(inputs)}, {sum(map(os.path.getsize, paths)) / 1e6:.0f} MB)", flush=True)
        for t, x in sorted(got.items(), key=lambda e: e[1]["wall"] if isinstance(e[1], dict) else 1e9):
            if isinstance(x, str): print(f"    {t:12} {x}", flush=True)
            else: print(f"    {t:12}{x['wall']:9.3f}s  {x['wall'] / mine['wall']:7.2f}x   cpu {x['cpu']:8.3f}s   {x['memory'] / 1e6:7.0f} MB   {x['fastest']:.3f} to {x['slowest']:.3f}", flush=True)
    if o.json:
        with open(o.json, "w") as f: json.dump(out, f, indent=1)
    sys.exit(1 if lost else 0)


if __name__ == "__main__": main()
