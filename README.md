# is-jolt-fast-yet

Tracks relative runtime performance of Clojure dialects over time, with
[jolt](https://github.com/jolt-lang/jolt) added next to Clojure, babashka and
jank. It's a fork of [kylc/is-jank-fast-yet](https://github.com/kylc/is-jank-fast-yet)
and runs the same benchmarks.

Results: https://jlt-commons.github.io/is-jolt-fast-yet/

## Usage

Run the benchmark suite and produce an HTML output:

``` sh
./update.sh --run
```

That fetches every runtime through nix. If you don't have nix, `--local` uses
whatever `clj`, `bb`, `jank` and `jolt` are on your `PATH`. To render the
page it also needs [uv](https://docs.astral.sh/uv/), which it uses to put the
packages in `render-requirements.txt` into `.venv-render`, unless
`QUARTO_PYTHON` already points at a Python that has them:

``` sh
./update.sh --run --local
```

Run a subset of runtimes with `--only`:

``` sh
./update.sh --run --local --only jolt,clojure
```

Run using an alternative jank or jolt source:

``` sh
# Local checkout
./update.sh --run --source /path/to/jank-git
./update.sh --run --jolt-source /path/to/jolt-git

# Remote branch
./update.sh --run --source git+https://github.com/jank-lang/jank?ref=some-branch
./update.sh --run --jolt-source github:jolt-lang/jolt/some-branch
```

Add `--dryrun` to print the timings without saving them or rendering the page.

Afterwards, you can check the output `index.html` page for graphical results.

### Publishing

The page is served from the `gh-pages` branch, which holds `index.html` and
the `data/*.csv` history of every run. `update.sh` writes both into
`gh-pages-checkout/`, so check that branch out there once:

``` sh
git worktree add gh-pages-checkout gh-pages
```

Then `--publish` commits the new page and data and pushes `gh-pages`:

``` sh
./update.sh --run --local --publish
```

Leave out `--run` to re-render and republish from the saved data without
running the benchmarks again.

The page follows the reader's light or dark system setting, and the switch at
its top right flips it. `index.qmd` draws the charts with the light-mode
colours; `theme-charts.html` holds the dark-mode steps of the same hues and
restyles every chart when the theme changes, so a colour change goes in both
files.

### Reading the charts

Each bench gets two charts. The bar chart shows each runtime's latest run in
ms per call, on a log scale so that 0.1 ms and 400 ms both fit. A bar on a log
axis starts at the axis's left edge, which makes the left edge decide how long
the bars look. If plotly picks it, the edge lands just under the fastest run.
Then sleep_100's 103 ms and 104 ms came out as a stub next to a bar about 18
times as long. So `index.qmd` starts the axis a whole power of ten below the
fastest run, and two runs that take about the same time get bars of about the
same length.

The line chart shows each run as a multiple of a baseline: the first run of
whichever plain runtime was fastest at the start. The native series are left
out of the baseline, so they can sit below 1x. The y-axis always covers at
least 1x to 1.5x. Without that floor, plotly zoomed in on whatever spread the
data had, and on sleep_100 a run 0.9% slower than the others reached the top
of the chart. A bench with a wider spread gets a taller axis as usual.

## How jolt is measured

Each runtime loads its own copy of the `harness` namespace from `lib/`. jolt
prefers `lib/harness.jolt` over `lib/harness.clj`, the way bb takes
`harness.bb` and jank takes `harness.jank`. The jolt harness runs the
expression 3 times as warmup, then times 100 more calls and reports the mean.
Since jolt compiles ahead of time there's no JIT to warm, so the warmup only
keeps first-call setup out of the samples.

The benches need no jolt-specific branches. jolt matches `:clj` in reader
conditionals, so `ray` and `sleep_100` take the `Math/*` and `Thread/sleep`
paths.

### jolt-native and jank-native

Both jolt and jank let you move a hot loop out of Clojure and into native
code, and two extra runners show what that buys. The shared benches stay plain
Clojure, so the `jolt` and `jank` series are still a like-for-like comparison.
For each bench, `jolt-native` runs `benches/jolt-native/<bench>.jolt` and
`jank-native` runs `benches/jank-native/<bench>.jank`. A runner with no file
for a bench skips it.

jolt uses [native regions](https://jolt-lang.net/docs/native-regions.html)
(`jolt.native`): a block of Clojure that's checked, translated to C, and
JIT-compiled in process under `jolt run`. jank uses `cpp/raw`, which takes a
string of C++ that jank's clang JIT compiles. A region keeps Clojure's checks
(long overflow raises, array indexes are bounds-checked), while the C++
versions are plain C++ that check neither, so `jank-native` gets a little head
start.

Three benches have native versions in both. A region only takes numbers and
primitive arrays, and the C++ versions cover the same three so the two series
line up:

| bench | jolt-native | jank-native |
|---|---|---|
| `fib_naive` | the recursion as a `defnative` helper | the recursion as a C++ function |
| `loop_count` | the loop in a region | the loop in C++ |
| `histogram` | the binning loop over a `double-array` | the binning loop over a `std::vector<double>` |

Neither can take `loop_count`'s `stop?` function, so both write `zero?` in.
The `histogram` samples are copied into the native array once, before
timing starts, just as the shared bench builds its vector before timing. The
timed call bins them natively and returns the bins as a persistent vector.

The C++ `loop_count` has an empty `asm volatile` statement in its body.
Without it, clang at `-O3` turns the whole loop into `return n` and the bench
measures about 4ns. The statement emits no instructions, so the loop still
costs one increment per iteration.

`ray`, `primes`, `ruuter` and `sleep_100` have no native version. They work
on maps, lazy seqs, strings, `rand` or sleeping, none of which a region
accepts.

### How the two native calls compare

The `fib_naive` versions show the difference. In jank you write C++ in a
string and call it through `cpp/`:

```clojure
(cpp/raw "
long ijfy_fib(long n)
{ return n <= 1 ? n : ijfy_fib(n - 1) + ijfy_fib(n - 2); }
")

(cpp/ijfy_fib 30)   ; jank's boxed 30 converts to long at the call
```

In jolt you write Clojure, and jolt translates it to C:

```clojure
(require '[jolt.native :refer [native defnative]])

(defnative fib [n]
  (if (<= n 1) n
      (+ (fib (- n 1)) (fib (- n 2)))))

(defn fib-native [^long n]
  (native [^long n] (fib n)))   ; the hints say what crosses into C
```

jolt has no inline C-string form. The nearest thing to `cpp/raw` is C kept in
a separate library under `:jolt/native` in `deps.edn`, with each function
declared through `defextern`:

```clojure
(defextern ^long next-seed [^long s] {:c "xs_next" :header "xorshift.h"})
```

| | jank `cpp/raw` and `cpp/` | jolt `native` and `defnative` |
|---|---|---|
| What you write | any C++ as a string, including templates, the STL and `#include` | a subset of Clojure: `let`, `loop`, arithmetic, arrays, `Math/*` |
| Compiled by | jank's bundled clang, JIT at `-O3` | MIR's C compiler JIT inside jolt, or `cc` under `jolt build` |
| Types | any C++ type, with jank converting boxed values at the call | `long`, `double`, `boolean`, and `doubles`, `longs` or `bytes` arrays |
| Checks | none: overflow is undefined behaviour, indexes aren't bounds-checked, a bad pointer crashes | overflow raises `ArithmeticException`, bad indexes raise, and an ownership checker frees owned arrays and rules out leaks at compile time |
| Results | whatever the C++ computes | the same results and exceptions as hinted Clojure on the JVM |
| Data in | no direct hand-off of a jank collection, so `histogram` pushes each sample into a global `std::vector` during setup | a `double-array` is borrowed in place, with no copy |
| Data out | one call per element (`cpp/ijfy_bin k`) | an array the region owns comes back as a fresh `long-array` |
| Optimizer | full clang `-O3`, which reduced `loop_count` to `return n` until the `asm volatile` went in | no loop folding seen in these benches, and a range analysis removes checks it can prove never fire |
| Other native code | any C++ function, constructor or member through `cpp/` | `defnative` helpers, or C declared with `defextern` |
| Built at runtime | `cpp/raw` is itself evaluated at runtime | `native-fn` compiles a region from quoted forms |

So jank gives you all of C++ and none of its safety, in a string jank can't
check until clang compiles it. jolt keeps the code in Clojure along with
Clojure's checks and answers, but only for numeric code over primitive arrays.
Anything else means writing C separately and binding it with `defextern`.
On these benches jank-native comes out ahead, which is what you'd expect from
clang `-O3` compiling unchecked C++ against MIR compiling checked C. The page
shows by how much.

jank renamed its eager-JIT flag from `--eagerness eager` to `--eager`. The
harness passes `--eager` by default. `--local` switches to the old spelling when
the installed jank still uses it, and `IJFY_JANK_EAGER_FLAG` overrides it
either way.

The jank harness times with `jank.perf` when it can. The jank 0.1 build of
2026-11-27 fails to compile `jank.perf` (its `stats.jank` calls `cpp/pow` on a
boxed number), so when the require fails, `lib/harness.jank` falls back to a
plain loop: 3 warmup calls, then the mean of 100 timed calls, the same as the
jolt harness. A jank that loads `jank.perf` goes back to it with no change
here.

The ruuter bench needs the submodule:

``` sh
git submodule update --init
```
