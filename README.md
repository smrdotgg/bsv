# bsv

[xsv](https://github.com/BurntSushi/xsv), rewritten from scratch in [Blood](https://blood-lang.org). Same commands, same options, same output, 6 to 44 times as fast on 4 cores.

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
  <img alt="How many times as fast as xsv bsv and the fastest of the others are, for 14 tasks" src="bench/results/chart-light.svg">
</picture>

All programs on Linux x64. The first column is bsv's time, and the others take that many times as long:

<!-- programs: bench/report.py -->

| | bsv | xsv | dsv | qsv | qsv, index | xan | zsv | csvtk | wc, cut, tr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Count records | 19 ms | 37× | 37× | 21× |  | 2.3× | 1.79× | 130× | 2.6× |
| Count records with quotes | 33 ms | 22× | 22× | 19× |  | 2.8× | 1.42× | 47× |  |
| Select two columns | 55 ms | 16× | 15× | 16× |  | 5.7× | 2.5× | 41× | 14× |
| Reorder all columns | 81 ms | 14× | 15× | 14× |  | 6.2× |  | 30× |  |
| Select from quoted text | 80 ms | 9.4× | 9.4× | 8.5× |  | 3.2× | 8.0× | 17× |  |
| Commas to tabs | 65 ms | 26× | 26× | 30× |  | 20× | 15× | 58× | 3.2× |
| Search a column | 44 ms | 17× | 17× | 18× | 10× | 120× |  | 53× |  |
| Search everywhere | 52 ms | 14× | 12× | 11× | 5.7× | 21× | 3.0× |  |  |
| Frequencies of one column | 77 ms | 6.6× | 6.4× | 10× | 4.1× | 1.89× |  | 32× |  |
| Frequencies of all columns | 0.74 s | 6.9× | 6.2× | 4.7× | 2.7× | 4.7× |  |  |  |
| Statistics | 0.23 s | 6.5× | 5.6× | 9.1× | 4.5× | 5.4× |  |  |  |
| Statistics, all of them | 0.90 s | 20× | 19× | 6.3× | 2.9× | 7.3× |  |  |  |
| Sort by text | 0.51 s | 18× | 18× | 14× |  | 11× |  | 15× |  |
| Sort by number | 0.48 s | 38× | 32× | 20× |  | 13× |  | 24× |  |
| Join with a small table | 0.18 s | 44× | 44× | 8.7× |  | 19× |  | 47× |  |
| Join two large tables | 0.34 s | 44× | 44× | 4.2× |  | 26× |  | 40× |  |
| Slice from the middle | 14 ms | 33× | 32× | 59× |  | 11× |  |  |  |
| Align in a table | 40 ms | 11× | 12× | 9.7× |  |  |  | 21× |  |

<!-- end of programs -->

Empty means that a program has no such command.

The program that comes closest on each machine, and how many times as long as bsv it takes:

<!-- machines: bench/report.py -->

| | Linux x64 | Linux x64, 4 times the data | Linux arm64 | macOS arm64 |
|---|---|---|---|---|
| Count records | 1.79× zsv | 2.1× zsv | 1.64× xan | 1.72× zsv |
| Count records with quotes | 1.42× zsv | 2.4× zsv | 1.92× xan | 1.33× zsv |
| Select two columns | 2.5× zsv | 2.7× zsv | 7.4× xan | 2.5× zsv |
| Reorder all columns | 6.2× xan | 5.1× xan | 6.3× xan | 7.5× xan |
| Select from quoted text | 3.2× xan | 3.7× xan | 5.3× xan | 3.9× xan |
| Commas to tabs | 3.2× tr | 2.9× tr | 4.4× tr | 13× zsv |
| Search a column | 10× qsv, index | 9.3× qsv, index | 6.3× qsv, index | 3.8× qsv, index |
| Search everywhere | 3.0× zsv | 2.8× zsv | 3.1× qsv, index | 2.3× zsv |
| Frequencies of one column | 1.89× xan | 2.8× xan | 2.3× xan | 2.9× xan |
| Frequencies of all columns | 2.7× qsv, index | 3.5× qsv, index | 5.1× qsv, index | 3.5× qsv, index |
| Statistics | 4.5× qsv, index | 4.7× qsv, index | 3.7× qsv, index | 5.1× qsv, index |
| Statistics, all of them | 2.9× qsv, index | 3.1× qsv, index | 2.9× qsv, index | 2.8× qsv, index |
| Sort by text | 11× xan | 12× xan | 13× xan | 12× qsv |
| Sort by number | 13× xan | 17× xan | 19× xan | 24× xan |
| Join with a small table | 8.7× qsv joinp | 8.1× qsv joinp | 18× xan | 9.6× qsv joinp |
| Join two large tables | 4.2× qsv joinp | 4.5× qsv joinp | 26× xan | 4.8× qsv joinp |
| Slice from the middle | 11× xan | 19× xan | 11× xan | 6.6× xan |
| Align in a table | 9.7× qsv | 11× qsv | 11× qsv | 11× qsv |

<!-- end of machines -->

- GitHub's runners do this, so you can [run it yourself](.github/workflows/bench.yml). x64 and arm64 have 4 cores and the Mac has 3. Figures are medians of 5 runs, with the inputs in memory. With 4 times the data, up to 2.2 GB, it's 3 runs. Programs that take very long get fewer.
- All programs do a task on the same machine, but not every task is done on the same one, and GitHub has several kinds. So compare programs, not tasks.
- xsv 0.13.0, [dsv](https://github.com/ssmurfgg04-gif/dsv) 0.13.2, [qsv](https://github.com/dathere/qsv) 30.0.0, [xan](https://github.com/medialab/xan) 0.61.0, [zsv](https://github.com/liquidaty/zsv) 1.4.4, [csvtk](https://github.com/shenwei356/csvtk) 0.39.0, and the `wc`, `cut` and `tr` of the system. All use every core where they can, and zsv its fast parser.
- "qsv, index" has an index of the file, which it needs to use all cores. For xsv and dsv it is the better of with and without. Making the index isn't counted. bsv doesn't need one.
- qsv's joins are the better of `join` and `joinp`. Its build for Linux arm64 has no `joinp`.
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
- `--version` says it is bsv, unless you call it `xsv`.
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
