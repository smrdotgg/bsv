#!/usr/bin/env python3
"""Runs random command lines on random CSV with the real xsv and with bsv, and compares what they do.

    tests/compare.py --xsv PATH --bsv PATH [--seconds 40] [--seed N] [--only count,select] [--jobs 3]

Standard output, standard error, the exit code and any files written have to be the same.
"""
import argparse, collections, csv, io, os, random, re, shutil, subprocess, sys, tempfile, threading, time

WORDS = [b"a", b"b", b"ab", b"abc", b"foo", b"bar", b"baz", b"New York", b" x", b"x ", b"\xc3\xa9t\xc3\xa9", b"\xe2\x82\xac", b"\xff\xfe", b"A", b"Foo", b"-", b"0", b"1", b"2", b"10", b"-5", b"3.14", b"1e3", b"+7", b"007", b"1.50", b"NaN", b"inf", b"", b"", b"9223372036854775807", b"9223372036854775808", b"0.1", b"-0", b"-0.0", b".5", b"5.", b"1_0", b" 1", b"'", b"\xc2\xa0y", b"\t", b"x\ty"]


def quoted(f, q=b'"'):
    return q + f.replace(q, q + q) + q


def field(r, wild):
    k = r.random()
    if k < 0.75:
        f = r.choice(WORDS)
    elif k < 0.9:
        f = str(r.randint(-50, 50)).encode()
    else:
        f = bytes(r.choice(b"abcxyz019 .-") for _ in range(r.choice([1, 3, 8, 30, 70, 150])))
    k = r.random()
    if k < 0.12:
        f = quoted(f + r.choice([b"", b",", b"\n", b'"', b'""', b"\r\n", b", ", b"x"]) + r.choice([b"", b"y"]))
    elif k < 0.2:
        f = quoted(f)
    elif k < 0.2 + wild:
        f = r.choice([b'"', b'a"b', b'"a"b', b'"a" ', b'""a', b' "q"', b'"a""', b'"""', b'a""', b'"a"b"c"'])
    return f


def table(r, numeric=False):
    """Some CSV, how many columns it has, and whether it can be trusted to be regular."""
    cols = r.choice([1, 1, 2, 3, 3, 4, 7])
    rows = r.choice([0, 1, 2, 3, 5, 10, 30, 100, 300])
    delim = r.choice([b","] * 8 + [b";", b"\t"])
    end = r.choice([b"\n"] * 6 + [b"\r\n"] * 3 + [b"\r"])
    wild = r.choice([0, 0, 0, 0.02, 0.1])
    uneven = r.random() < 0.12
    blank = r.random() < 0.2
    out = []
    if r.random() < 0.05:
        out.append(b"\xef\xbb\xbf")
    names = [r.choice([b"h%d" % i, b"h%d" % i, b"name", b"a b", b'"q,%d"' % i, b"x-y", b""]) for i in range(cols)]
    if rows or r.random() < 0.8:
        out.append(delim.join(names) + end)
    pool = [[str(r.choice([r.randint(-1000, 1000), round(r.uniform(-5, 5), r.randint(0, 6))])).encode() for _ in range(12)] for _ in range(cols)]
    kinds = [r.random() < (0.9 if numeric else 0.3) for _ in range(cols)]
    for i in range(rows):
        n = cols
        if uneven and r.random() < 0.05:
            n = max(1, cols + r.choice([-1, 1, 2]))
        fs = [r.choice(pool[c]) if c < cols and kinds[c] and r.random() < 0.97 else field(r, wild) for c in range(n)]
        fs = [quoted(f) if delim in f and not f.startswith(b'"') else f for f in fs]
        out.append(delim.join(fs) + (end if i < rows - 1 or r.random() < 0.8 else b""))
        if blank and r.random() < 0.1:
            out.append(end * r.randint(1, 3))
    return b"".join(out), cols, delim


def tidy(r):
    """A bigger table without anything unusual, or with very little of it."""
    cols = r.choice([1, 2, 2, 3, 5, 9, 70])
    wild = r.choice([0, 0, 0.0005, 0.01])
    longest = r.choice([3, 12, 60, 300])
    share = r.choice([0, 0.01, 0.5])
    end = r.choice([b"\n"] * 5 + [b"\r\n", b"\r"])
    # Two of these look like one quoted field, and with the line break in it, the number of fields is right.
    inches = r.random() < 0.15
    size = r.choice([4000, 9000, 20000, 70000])
    # Where a record is that has one field more or less.
    uneven = r.randrange(size) if r.random() < 0.2 else -1
    out = []
    while size > 0:
        fs = []
        n = cols
        if size <= uneven:
            n, uneven = max(1, cols + r.choice([-1, 1])), -1
        for _ in range(n):
            n = r.randrange(longest)
            if r.random() < wild:
                fs.append(field(r, 0.5))
            elif r.random() < share:
                fs.append(b'"' + b"".join(r.choice([b"a", b"bc ", b",", b"\n", b'""']) for _ in range(n)) + b'"')
            else:
                fs.append(b"x" * n)
        if inches:
            fs[-1] = b'5"'
        out.append(b",".join(fs) + end * (2 if r.random() < wild / 10 else 1))
        size -= len(out[-1])
    t = b"".join(out)
    return t[:r.choice([4096, 8192, len(t) - 1])] if r.random() < 0.3 else t


def selection(r, cols):
    def one():
        k = r.random()
        if k < 0.6:
            return str(r.randint(1, cols + (r.random() < 0.05)))
        if k < 0.9:
            return "h%d" % r.randint(0, cols - 1)
        return r.choice(["name", '"a b"', '"x-y"', "name[1]", "h0[0]", "1[", '"', "h0]", "é", "name[x]", "name[]", "", "0", "+1"])
    parts = []
    for _ in range(r.choice([1, 1, 1, 2, 3])):
        k = r.random()
        parts.append(one() if k < 0.7 else one() + "-" + one() if k < 0.9 else r.choice([one() + "-", "-" + one(), "-"]))
    return r.choice(["", "", "", "", "!"]) + ",".join(parts)


def common(r, delim, headers=True, output=True):
    a = []
    if delim != b"," and r.random() < 0.95:
        a += r.choice([["-d", delim.decode()], ["--delimiter=" + delim.decode()], ["-d" + delim.decode()]] + ([["-d", "\\t"]] if delim == b"\t" else []))
    elif r.random() < 0.02:
        a += ["-d", r.choice(["ab", "", "é"])]
    if headers and r.random() < 0.3:
        a.append(r.choice(["-n", "--no-headers"]))
    if output and r.random() < 0.15:
        a += ["-o", "out/result.csv"]
    return a


def count(r):
    t, _, d = table(r)
    if r.random() < 0.3:
        t, d = tidy(r), b","
    return ["count"] + common(r, d, output=False), {"in.csv": t}


def select(r):
    t, c, d = table(r)
    return ["select"] + common(r, d) + ["--", selection(r, c)], {"in.csv": t}


def fmt(r):
    t, _, d = table(r)
    a = []
    for f, vs in (("-t", [",", ";", "\\t", "|", "\n"]), ("--quote", ["'", '"', "a"]), ("--escape", ["\\", "'"])):
        if r.random() < 0.3:
            a += [f, r.choice(vs)]
    a += [f for f in ["--crlf", "--ascii", "--quote-always"] if r.random() < 0.2]
    return ["fmt"] + a + common(r, d, headers=False), {"in.csv": t}


def input_(r):
    t, _, d = table(r)
    a = []
    if r.random() < 0.4:
        a += ["--quote", r.choice(["'", '"', "a"])]
    if r.random() < 0.4:
        a += ["--escape", r.choice(["\\", "'", "a"])]
        t = t.replace(b'""', b'\\"')
    if r.random() < 0.3:
        a.append("--no-quoting")
    return ["input"] + a + common(r, d, headers=False), {"in.csv": t}


def cat(r):
    n = r.choice([1, 1, 2, 2, 3])
    files = {}
    for i in range(n):
        t, _, d = table(r)
        if i and r.random() < 0.7:
            t = files["0.csv"]
        files["%d.csv" % i] = t
    how = r.choice(["rows", "columns"])
    names = [r.choice(sorted(files)) for _ in range(n)] if r.random() < 0.2 else sorted(files)
    return ["cat", how] + (["-p"] if r.random() < 0.3 else []) + common(r, d) + names, files


def fixlengths(r):
    t, c, d = table(r)
    a = ["-l", str(r.randint(0, c + 2))] if r.random() < 0.6 else []
    return ["fixlengths"] + a + common(r, d, headers=False), {"in.csv": t}


def flatten(r):
    t, _, d = table(r)
    a = []
    if r.random() < 0.3:
        a += ["-c", str(r.randint(0, 6))]
    if r.random() < 0.3:
        a += ["-s", r.choice(["", "-----", "é"])]
    return ["flatten"] + a + common(r, d, output=False), {"in.csv": t}


def headers(r):
    files = {}
    for i in range(r.choice([1, 1, 2, 3])):
        t, _, d = table(r)
        files["%d.csv" % i] = t
    a = [f for f in ["-j", "--intersect"] if r.random() < 0.3]
    return ["headers"] + a + common(r, d, headers=False, output=False) + sorted(files), files


def index(r):
    t, _, d = table(r)
    return ["index"] + common(r, d, headers=False), {"in.csv": t}


def slice_(r):
    t, _, d = table(r)
    if r.random() < 0.2:
        t, d = tidy(r), b","
    a = []
    for f, p in (("-s", 0.5), ("-e", 0.4), ("-l", 0.3), ("-i", 0.2)):
        if r.random() < p:
            a += [f, str(r.choice([0, 1, 2, 3, 5, 10, 50, 100]))]
    return ["slice"] + a + common(r, d), {"in.csv": t}


def table_(r):
    t, _, d = table(r)
    if r.random() < 0.1:
        t = t.split(b"\n", 1)[0] + b"\n" + t.split(b"\n", 1)[-1] * r.randint(2, 40)
    a = []
    for f, p in (("-w", 0.3), ("-p", 0.3), ("-c", 0.3)):
        if r.random() < p:
            a += [f, str(r.randint(0, 9))]
    return ["table"] + a + common(r, d, headers=False), {"in.csv": t}


def search(r):
    t, c, d = table(r)
    a = [f for f in ["-v", "-i"] if r.random() < 0.3]
    if r.random() < 0.4:
        a += ["-s", selection(r, c)]
    pattern = r.choice(["a", "b", "^a", "a$", "^$", "[0-9]+", "\\d", "\\w{3}", "foo|bar", ".", "^.$", "é", "É", "x y", "(ab)+", "\\bb", "\\s", "^\\s", '"', ",", "\\.", "[^a]", "\\W", "a.*b", "^[+-]?\\d+$", "(?i)FOO", "\\pL", "\n"])
    if r.random() < 0.3:
        # Anything at all, most of which is no pattern.
        pattern = "".join(r.choice(["a", "b", "é", "(", ")", "[", "]", "{", "}", "*", "+", "?", "|", "^", "$", ".", "\\", "-", ",", "1", "2", ":", "(?", "(?i)", "(?x)", "(?P<", ">", "\\p", "\\pL", "\\x", "\\d", "\\b", "[^", "[:alpha:]", "&&", "--", " ", "#", "\\n", "\\x{", "{2}", "{1,3}"]) for _ in range(r.randint(1, 6)))
    return ["search"] + a + common(r, d) + ["--", pattern], {"in.csv": t}


def split(r):
    t, _, d = table(r)
    a = ["-s", str(r.choice([0, 1, 2, 3, 7, 50]))] if r.random() < 0.8 else []
    if r.random() < 0.2:
        a += ["--filename", r.choice(["{}", "x{}y", "/x", "{}{}", "n/{}"])]
    return ["split"] + a + common(r, d, output=False) + [r.choice(["parts", "a/b/c", "out", "out/", "."])], {"in.csv": t}


def partition(r):
    t, c, d = table(r)
    if sys.platform == "darwin":
        # There, files whose names only differ in case are the same one.
        t = t.lower()
    a = ["-p", str(r.randint(0, 3))] if r.random() < 0.3 else []
    if r.random() < 0.2:
        a += ["--filename", r.choice(["{}", "x{}y", "/x", "{}{}", "n/{}", "n{}/z"])]
    return ["partition"] + a + common(r, d, output=False) + ["--", selection(r, c) if r.random() < 0.2 else str(r.randint(1, c)), r.choice(["parts", "a/b/c", "out"])], {"in.csv": t}


def sample(r):
    t, _, d = table(r)
    return ["sample"] + common(r, d) + [str(r.choice([0, 1, 2, 5, 20, 1000]))], {"in.csv": t}


def frequency(r):
    t, c, d = table(r)
    a = [f for f in ["--asc", "--no-nulls"] if r.random() < 0.3]
    if r.random() < 0.7:
        a += [r.choice(["-l", "--limit"]), str(r.choice([0, 0, 1, 2, 3, 5, 20]))]
    if r.random() < 0.4:
        a += ["-s", selection(r, c)]
    if r.random() < 0.2:
        a += ["-j", str(r.randint(0, 3))]
    return ["frequency"] + a + common(r, d), {"in.csv": t}


def stats(r):
    t, c, d = table(r, numeric=True)
    a = [f for f in ["--everything", "--mode", "--cardinality", "--median", "--nulls"] if r.random() < 0.3]
    if r.random() < 0.4:
        a += ["-s", selection(r, c)]
    # With an index, xsv adds up parts of the file on their own, and then the last digits depend on
    # how many processors there are.
    return ["stats", "-j", "1"] + a + common(r, d), {"in.csv": t}


def sort(r):
    t, c, d = table(r, numeric=True)
    a = [f for f in ["-N", "-R"] if r.random() < 0.4]
    if r.random() < 0.6:
        a += ["-s", selection(r, c)]
    return ["sort"] + a + common(r, d), {"in.csv": t}


def join(r):
    t, c, d = table(r)
    u, e, f = table(r)
    if r.random() < 0.7:
        # Something in common.
        u, e = t, c
        if r.random() < 0.7:
            head, *rest = t.split(b"\n")
            r.shuffle(rest)
            u = b"\n".join([head] + rest[: r.randint(0, len(rest))])
    a = r.choice([[], [], ["--left"], ["--right"], ["--full"], ["--cross"], ["--left", "--right"]])
    a += [f for f in ["--no-case", "--nulls"] if r.random() < 0.3]
    k = r.random()
    if k < 0.75:
        one, other = str(r.randint(1, c)), str(r.randint(1, e))
    elif k < 0.9 and c > 1 and e > 1:
        one, other = "1,2", "2,1"
    else:
        one, other = selection(r, c), selection(r, e)
    return ["join"] + a + common(r, d) + ["--", one, "1.csv", other, r.choice(["2.csv"] * 9 + ["1.csv"])], {"1.csv": t, "2.csv": u}


MAKERS = {f.__name__.rstrip("_"): f for f in [count, select, fmt, input_, cat, fixlengths, flatten, headers, index, slice_, table_, search, split, partition, sample, frequency, stats, sort, join]}


def lines_for_errors(r, only):
    name = r.choice(only)
    return [name] + r.sample(["-h", "--help", "--bogus", "-x", "--no-header", "--output", "-o", "--version", "a", "b", "c", "--no-headers=1", "-", "--"], r.randint(0, 3)), {}


def run(exe, args, stdin, cwd, env):
    p = subprocess.run([exe] + args, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=env, timeout=30)
    files = {}
    for base, _, names in os.walk(cwd):
        for n in names:
            path = os.path.join(base, n)
            with open(path, "rb") as f:
                files[os.path.relpath(path, cwd)] = f.read()
    return p.returncode, p.stdout, p.stderr, files


def tame(args, result, opts, env):
    """What has to be the same, for commands with a random side."""
    code, out, err, files = result
    if args[0] == "sample" and "1000" not in args:
        if b"but the previous record has" in err:
            # Whether an uneven record gets in the way is random as well.
            return None
        # Which records come out is random, but not how many.
        def count(text):
            return subprocess.run([opts.xsv, "count", "-n"], input=text, stdout=subprocess.PIPE).stdout
        return code, count(out), err, {k: v if k.startswith("in.csv") else count(v) for k, v in files.items()}
    if args[0] == "sort" and code == 1:
        # The released program makes the output before it reads the input. Its own source, and bsv,
        # do that afterwards, so that a file can be sorted in place.
        return code, out, err, {k: v for k, v in files.items() if v or k.startswith("in.csv")}
    if args[0] == "partition" and code == 1 and b"os error" in err:
        # A file that can't be made stops xsv at its first record. bsv gathers the records first, so
        # the other files have more in them. Some systems spell the reason differently.
        return code, out, err.replace(b"Filename", b"File name"), sorted(k for k in files if k.startswith("in.csv"))
    if args[0] == "frequency":
        limit = next((int(args[i + 1]) for i, a in enumerate(args[:-1]) if a in ("-l", "--limit") and args[i + 1].isdigit()), 10)

        def table_of(text):
            rows = [tuple(x) for x in csv.reader(io.StringIO(text.decode("latin-1"), newline="")) if x]
            sizes = collections.Counter(x[0] for x in rows)
            # Values that are as frequent come in any order, and which of them the limit cuts off is
            # random as well.
            cut = {(x[0], x[-1]) for i, x in enumerate(rows) if sizes[x[0]] >= limit > 0 and (i + 1 == len(rows) or rows[i + 1][0] != x[0])}
            # Columns that share a name can't be told apart.
            return [(x[0], x[-1]) for x in rows], sorted(x for x in rows if (x[0], x[-1]) not in cut and not sizes[x[0]] > limit > 0)
        return code, table_of(out), err, {k: v if k.startswith("in.csv") else table_of(v) for k, v in files.items()}
    return result


def case_clash(text):
    """Whether two words are the same but for their case."""
    words = set(re.findall(rb"[^\W_]+", text))
    return len(words) != len({w.lower() for w in words})


def one(seed, opts, tmp):
    r = random.Random(seed)
    args, files = lines_for_errors(r, opts.only) if r.random() < 0.05 else MAKERS[r.choice(opts.only)](r)
    stdin = b""
    indexed = False
    if "in.csv" in files:
        k = r.random()
        if k < 0.25 and args[0] not in ("index", "join", "fixlengths"):
            stdin = files.pop("in.csv")
            if r.random() < 0.5:
                args.append("-")
        else:
            args.append("in.csv")
            indexed = args[0] in ("count", "slice", "split", "frequency", "stats", "sample") and r.random() < 0.3
    env = {"PATH": "/usr/bin"}
    if r.random() < 0.05:
        env["XSV_TOGGLE_HEADERS"] = "1"
    results = []
    for which, exe in (("xsv", opts.xsv), ("bsv", opts.bsv)):
        cwd = os.path.join(tmp, "%d-%s" % (seed, which))
        os.makedirs(os.path.join(cwd, "out"))
        for name, data in files.items():
            with open(os.path.join(cwd, name), "wb") as f:
                f.write(data)
        if indexed:
            # Whether that works depends on the file, and then there is none.
            i = args.index("-d") if "-d" in args else None
            delim = args[i:i + 2] if i else [a for a in args if a.startswith("-d") or a.startswith("--delimiter")]
            path = os.path.join(cwd, "in.csv.idx")
            if subprocess.run([opts.xsv, "index"] + delim + ["in.csv"], cwd=cwd, stderr=subprocess.DEVNULL).returncode and os.path.exists(path):
                os.remove(path)
        e = dict(env)
        if which == "bsv":
            e["BSV_THREADS"] = str(r.choice([1, 2, 3, 4]))
            e["BSV_CHUNK"] = str(r.choice([1, 7, 64, 100, 1000, 5000, 1 << 20]))
        try:
            results.append(run(exe, args, stdin, cwd, e))
        except subprocess.TimeoutExpired:
            results.append(("timeout", b"", b"", {}))
        env_used = e
    a, b = results
    if sys.platform == "darwin" and args[0] == "partition":
        # Values that only differ in case would share a file.
        if case_clash(stdin or files.get("in.csv", b"")):
            return None
    if a[0] == 101 or a[0] == "timeout" or b"panicked" in a[2]:
        return None
    one, other = tame(args, a, opts, env), tame(args, b, opts, env)
    same = one == other or one is None or other is None
    for which in ("xsv", "bsv"):
        shutil.rmtree(os.path.join(tmp, "%d-%s" % (seed, which)))
    if same:
        return True
    return {"seed": seed, "args": args, "env": env_used, "stdin": stdin, "files": files, "xsv": a, "bsv": b}


def clip(b, n=600):
    return repr(b if len(b) <= n else b[:n] + b"...")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--xsv", required=True)
    p.add_argument("--bsv", required=True)
    p.add_argument("--seconds", type=float, default=40)
    p.add_argument("--seed", type=int, default=None, help="run only this case")
    p.add_argument("--start", type=int, default=None)
    p.add_argument("--only", default=",".join(MAKERS))
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--show", type=int, default=3, help="how many differences to print")
    opts = p.parse_args()
    opts.only = opts.only.split(",")
    tmp = tempfile.mkdtemp(prefix="bsv-compare-")
    # The program goes by the name it was started with.
    link = os.path.join(tmp, "bin")
    os.makedirs(link)
    os.symlink(os.path.abspath(opts.bsv), os.path.join(link, "xsv"))
    opts.bsv, opts.xsv = os.path.join(link, "xsv"), os.path.abspath(opts.xsv)
    start = opts.start if opts.start is not None else int(time.time()) * 1000
    seeds = iter([opts.seed]) if opts.seed is not None else iter(range(start, start + 10**9))
    until = time.time() + opts.seconds
    lock = threading.Lock()
    done, skipped, bad, broken = 0, 0, [], []

    def work():
        nonlocal done, skipped
        while time.time() < until and len(bad) < 50:
            with lock:
                seed = next(seeds, None)
            if seed is None:
                return
            try:
                x = one(seed, opts, tmp)
            except Exception as e:
                broken.append("seed %d: %r" % (seed, e))
                return
            with lock:
                done += 1
                if x is None:
                    skipped += 1
                elif x is not True:
                    bad.append(x)

    threads = [threading.Thread(target=work) for _ in range(opts.jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    shutil.rmtree(tmp)
    bad.sort(key=lambda x: sum(map(len, x["files"].values())))
    for x in bad[: opts.show]:
        print("--- seed %d: xsv %s" % (x["seed"], " ".join(map(repr, x["args"]))))
        print("env", {k: v for k, v in x["env"].items() if k != "PATH"}, "stdin", clip(x["stdin"]))
        for n, d in x["files"].items():
            print("file", n, clip(d))
        for k, what in enumerate(["exit", "stdout", "stderr"]):
            if x["xsv"][k] != x["bsv"][k]:
                print(what, "xsv", clip(x["xsv"][k]) if k else x["xsv"][k])
                print(what, "bsv", clip(x["bsv"][k]) if k else x["bsv"][k])
        for n in sorted(set(x["xsv"][3]) | set(x["bsv"][3])):
            if x["xsv"][3].get(n) != x["bsv"][3].get(n):
                print("file", n, "xsv", clip(x["xsv"][3].get(n, b"<none>")))
                print("file", n, "bsv", clip(x["bsv"][3].get(n, b"<none>")))
    print("%d cases from seed %d, %d without an answer from xsv, %d different" % (done, start, skipped, len(bad)))
    for b in broken:
        print("this script failed:", b)
    sys.exit(1 if bad or broken else 0)


if __name__ == "__main__":
    main()
