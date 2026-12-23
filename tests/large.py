#!/usr/bin/env python3
"""Compares bsv with xsv on files that take more than one piece to read.

    tests/large.py --xsv PATH --bsv PATH [--rows 60000] [--seed N] [--jobs 2]

Exit code 1 if anything differs.
"""
import argparse
import csv
import hashlib
import os
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

WORDS = ["London", "New York", "São Paulo", "Zürich", "東京", "a", "", "  padded ", "x" * 40, "Oslo", "lima", "Lima"]


def make(path, rows, seed, quotes):
    r = random.Random(seed)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\r\n" if seed % 2 else "\n")
        w.writerow(["id", "city", "amount", "score", "note", "key"])
        for i in range(rows):
            note = r.choice(WORDS)
            if quotes and r.random() < 0.3:
                note = r.choice(['said "hi", left', "two\nlines", 'a,b,"c"\n,"', "x\r\ny", '"', "1,2\n3,4\n5,6"])
            w.writerow([i, r.choice(WORDS), r.randint(-10**6, 10**6), round(r.gauss(0, 1000), r.choice([0, 1, 4])), note, r.randint(0, rows)])


CASES = [
    ["count", "{a}"], ["count", "{q}"],
    ["select", "3,1", "{a}"], ["select", "note,id", "{q}"], ["select", "!note", "{q}"],
    ["fmt", "-t", ";", "{q}"], ["fmt", "--crlf", "{a}"], ["fmt", "--quote-always", "{q}"], ["input", "{q}"],
    ["slice", "-s", "31000", "-l", "5000", "{q}"], ["slice", "-i", "59000", "{a}"], ["slice", "-s", "100", "{a}"],
    ["search", "-s", "city", "^L", "{q}"], ["search", "-v", "-i", "lima|oslo", "{a}"], ["search", "hi", "{q}"],
    ["sort", "{q}"], ["sort", "-s", "city,id", "{q}"], ["sort", "-N", "-s", "score", "{a}"], ["sort", "-N", "-R", "-s", "amount", "{q}"], ["sort", "-R", "-s", "note", "{q}"],
    ["stats", "--everything", "-j", "1", "{q}"], ["stats", "-j", "1", "{a}"],
    ["frequency", "-l", "0", "-s", "city,note", "{q}"],
    ["join", "key", "{q}", "id", "{a}"], ["join", "--left", "key", "{a}", "key", "{q}"], ["join", "--right", "id", "{a}", "key", "{q}"], ["join", "--full", "--no-case", "city,key", "{q}", "city,id", "{a}"],
    ["cat", "rows", "{a}", "{q}"], ["cat", "columns", "{a}", "{q}"], ["cat", "columns", "--pad", "{q}", "{a}"],
    ["fixlengths", "-l", "4", "{q}"], ["fixlengths", "{a}"],
    ["flatten", "{q}"], ["table", "{a}"], ["table", "{q}"], ["table", "-c", "5", "-w", "8", "-p", "3", "{q}"],
    ["headers", "{a}"],
    ["split", "-s", "7000", "out", "{q}"], ["partition", "city", "out", "{q}"], ["sample", "100000000", "{q}"],
]


def digest(exe, args, cwd, piped, env):
    env = dict(env, PATH="/usr/bin")
    os.makedirs(os.path.join(cwd, "out"), exist_ok=True)
    stdin = None
    if piped:
        stdin = open(args[-1], "rb")
        args = args[:-1]
    p = subprocess.run([exe] + args, cwd=cwd, env=env, stdin=stdin or subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = p.stdout
    if args[0] == "frequency":
        out = b"\n".join(sorted(out.split(b"\n")))
    files = {}
    for name in sorted(os.listdir(os.path.join(cwd, "out"))):
        with open(os.path.join(cwd, "out", name), "rb") as f:
            files[name] = hashlib.sha256(f.read()).hexdigest()
    return p.returncode, len(out), hashlib.sha256(out).hexdigest(), p.stderr, files


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--xsv", required=True)
    p.add_argument("--bsv", required=True)
    p.add_argument("--rows", type=int, default=60000)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--jobs", type=int, default=2)
    opts = p.parse_args()
    opts.xsv, opts.bsv = os.path.abspath(opts.xsv), os.path.abspath(opts.bsv)
    with tempfile.TemporaryDirectory() as tmp:
        names = {"a": os.path.join(tmp, "a.csv"), "q": os.path.join(tmp, "q.csv")}
        make(names["a"], opts.rows, opts.seed * 2, False)
        make(names["q"], opts.rows, opts.seed * 2 + 1, True)
        # Some values only differ in case, which files on a Mac can't.
        cases = [c for c in CASES if c[0] != "partition" or sys.platform != "darwin"]
        jobs = [(c, False) for c in cases] + [(c, True) for c in cases if c[0] in ("count", "select", "sort", "stats", "search", "fmt")]

        def one(job):
            i, (case, piped) = job
            args = [a.format(**names) for a in case]
            def run(which, exe, env):
                return digest(exe, args, os.path.join(tmp, "%d-%s" % (i, which)), piped, env)
            results = [run("xsv", opts.xsv, {})]
            # Small pieces have their borders in other places, and there are many more of them.
            for which, env in (("bsv", {}), ("bsv-small", {"BSV_THREADS": "3", "BSV_CHUNK": "50000"})):
                results.append(run(which, opts.bsv, env))
                if results[0] != results[-1]:
                    print("different: %s%s %r\n  xsv %r\n  bsv %r" % (" ".join(case), " < stdin" if piped else "", env, results[0], results[-1]))
                    return 1
            if results[0][0] and not results[0][4]:
                # A case that only checks an error message isn't worth its time.
                print("fails in both: %s: %r" % (" ".join(case), results[0][3]))
                return 1
            return 0

        with ThreadPoolExecutor(opts.jobs) as pool:
            bad = sum(pool.map(one, enumerate(jobs)))
    print("%d cases, %d different" % (len(jobs), bad))
    sys.exit(1 if bad else 0)


main()
