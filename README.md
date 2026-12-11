# is-jolt-fast-yet

Tracks relative runtime performance of Clojure dialects over time, with
[jolt](https://github.com/jolt-lang/jolt) added next to Clojure, babashka and
jank. It's a fork of [kylc/is-jank-fast-yet](https://github.com/kylc/is-jank-fast-yet)
and runs the same benchmarks.

## Usage

Run the benchmark suite and produce an HTML output:

``` sh
./update.sh --run
```

That fetches every runtime through nix. If you don't have nix, `--local` uses
whatever `clj`, `bb`, `jank` and `jolt` are on your `PATH`:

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

jank renamed its eager-JIT flag from `--eagerness eager` to `--eager`. The
harness passes `--eager` by default. `--local` switches to the old spelling when
the installed jank still uses it, and `IJFY_JANK_EAGER_FLAG` overrides it
either way.

The ruuter bench needs the submodule:

``` sh
git submodule update --init
```
