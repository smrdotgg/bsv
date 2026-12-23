# bsv

[xsv](https://github.com/BurntSushi/xsv), rewritten from scratch in [Blood](https://blood-lang.org). Same commands, same options, same output, on all cores.

## Install

On Linux (x64, arm64) and macOS 15 or later (Apple silicon):

```sh
curl -fsSL https://raw.githubusercontent.com/smrdotgg/bsv/main/install.sh | sh
```

This puts one file, `bsv`, in `~/.local/bin`. Run it again to update. Set `BSV_DIR` to put it elsewhere, or `BSV_VERSION` to get a certain version. The archives and their checksums are on the [releases page](https://github.com/smrdotgg/bsv/releases). Linux needs glibc 2.34 or later: Ubuntu 22.04, Debian 12, Fedora 35, RHEL 9, Amazon Linux 2023. Processors without AVX2 get a build of their own. There is no build for Intel Macs, Alpine or Windows.

Use it as you would `xsv`:

```sh
bsv headers orders.csv
bsv select city,amount orders.csv | bsv stats | bsv table
bsv search -s city '^San ' orders.csv | bsv frequency -s status
bsv join customer orders.csv id customers.csv > both.csv
```

Or make it your `xsv`, in scripts too. This works wherever that folder comes first in your `PATH`:

```sh
ln -s bsv ~/.local/bin/xsv
```

## Benchmarks

How many times as fast as xsv, on 4 x64 cores with half a gigabyte of CSV. Longer is better.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="bench/results/chart-dark.svg">
  <img alt="How many times as fast as xsv bsv and the fastest of the others are, for 13 tasks" src="bench/results/chart-light.svg">
</picture>

All programs on Linux x64. bsv's time is in seconds, and the others take that many times as long:

<!-- programs: bench/report.py -->

<!-- end of programs -->

✗ means that it fails, takes more than 150 seconds or needs more than 12 GB of memory. Empty means that it has no such command, or no build for the machine.

The program that comes closest on each machine, and how many times as long as bsv it takes:

<!-- machines: bench/report.py -->

<!-- end of machines -->

- GitHub's runners do this, so you can [run it yourself](.github/workflows/bench.yml). x64 and arm64 have 4 cores and the Mac has 3. Figures are medians of 5 runs, with the inputs in memory.
- All programs do a task on the same machine, but not every task is done on the same one, and GitHub has several kinds. So compare programs, not tasks.
- xsv 0.13.0, [dsv](https://github.com/ssmurfgg04-gif/dsv) 0.13.2, [qsv](https://github.com/dathere/qsv) 30.0.0, [xan](https://github.com/medialab/xan) 0.61.0, [zsv](https://github.com/liquidaty/zsv) 1.4.4, [csvtk](https://github.com/shenwei356/csvtk) 0.39.0, and the `wc`, `cut` and `tr` of the system. All use every core where they can, and zsv its fast parser.
- "qsv, index" has an index of the file, which it needs to use all cores. For xsv and dsv it is the better of with and without. Making the index isn't counted. bsv doesn't need one.
- qsv's joins are the better of `join` and `joinp`.
- The inputs are made up: orders with 12 columns, reviews with line breaks and quotes inside quotes, customers and payments.
- bsv holds what it needs in memory, as most of the others do. For `sort` that is about twice the file.

## Commands

| | |
|---|---|
| `cat` | Put files below or next to each other |
| `count` | Count records |
| `fixlengths` | Give all records the same number of fields |
| `flatten` | Show one field per line |
| `fmt` | Change the delimiter, quotes and line ends |
| `frequency` | Count how often values come up |
| `headers` | Show the names of the columns |
| `index` | Make an index, for `count` and `slice` |
| `input` | Read files with other quotes or escapes |
| `join` | Inner, left, right, full and cross joins |
| `partition` | Split into a file for each value of a column |
| `sample` | Pick records at random |
| `search` | Keep the records that match a regular expression |
| `select` | Pick, drop and reorder columns |
| `slice` | Keep a range of records |
| `sort` | Sort by some columns, as text or as numbers |
| `split` | Split into files of so many records |
| `stats` | Sum, range, mean, deviation, median, mode and so on |
| `table` | Line up the columns |

`bsv <command> --help` has the options. They are xsv's.

## Compatibility

Every command and option of xsv 0.13.0 works, and the output is the same byte for byte, error messages and exit codes included. xsv's indexes work too, in both directions.

Every push is tested on Linux x64, Linux arm64 and macOS:

- xsv's own tests, with bsv in the place of xsv
- thousands of random command lines and inputs, whose output and files have to equal xsv's. The inputs have odd quotes, line ends, encodings and lengths
- files of tens of megabytes, with line breaks inside quotes

What differs:

- `frequency` puts values that are as frequent in order. With xsv that order is another one every time.
- `stats` with an index gives the same digits as without. With xsv the last digits can depend on the number of cores.
- `sort -o` writes the file after it has read the input, so sorting a file in place works. xsv's source does the same, but its released program for Linux empties the file.
- It acts like the program xsv released in 2018. One built with a newer Rust, as Homebrew's is, writes `-0` where that writes `0`, and puts numbers in another order when some are NaN.
- `--version` says it is bsv.
- Where xsv crashes, bsv doesn't.

## How it works

- 64 bytes at a time are compared with the quote, the delimiter and the line ends. That gives a bit for each byte, and a few shifts tell which of them are inside quotes. Records and fields are positions in the file, and nothing is copied until it is written.
- Files are cut into pieces of a megabyte, one for each core at a time. Where a piece starts, inside or outside of quotes, is guessed from what follows. The piece before knows better, and in the rare case that the guess was wrong the piece is done again.
- `sort` compares the first eight bytes of values as one number, and seldom needs to look at the rest. `join` and `frequency` keep short values in the hash table itself.

## Build

Needs [Blood](https://blood-lang.org) 0.0.19 and Clang 16 or later.

```sh
blood pkg fetch
blood build --release -o bsv
```

## Test

```sh
blood test                              # unit tests
tests/xsv.sh build/xsv                  # builds xsv, which needs Rust
tests/xsv.sh build/xsv bsv              # xsv's own tests
tests/compare.py --xsv build/xsv/xsv --bsv ./bsv
tests/large.py --xsv build/xsv/xsv --bsv ./bsv
```

## License

[MIT](LICENSE). The help texts are xsv's, by Andrew Gallant. xsv's tests are downloaded when needed and aren't part of this repository.
