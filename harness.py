#!/usr/bin/env python3

import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

CLJ_CMD = os.environ.get("IJFY_CLJ_CMD", "clj")
BB_CMD = os.environ.get("IJFY_BB_CMD", "bb")
JANK_CMD = os.environ.get("IJFY_JANK_CMD", "jank")
JOLT_CMD = os.environ.get("IJFY_JOLT_CMD", "jolt")

# jank's eager-JIT flag. Older releases, such as the Homebrew 0.1-alpha,
# spell it "--eagerness eager" and reject "--eager".
JANK_EAGER_FLAG = os.environ.get("IJFY_JANK_EAGER_FLAG", "--eager").split()

# Comma-separated runner names to run, e.g. "jolt,clojure". Empty runs all.
RUNNERS = [r for r in os.environ.get("IJFY_RUNNERS", "").split(",") if r]

DRYRUN = os.environ.get("IJFY_DRYRUN", "False").lower() == "true"
OUTPUT_DIR = os.environ["IJFY_OUTPUT_DIR"]


def parse_time_macro(s: str):
    m = re.search(r"Elapsed time: (\S+) s", s)
    if not m:
        raise RuntimeError("invalid time macro format")
    return float(m.group(1))


class SkipBenchmark(Exception):
    """The runner has no version of this bench."""


class Runner:
    def name(self) -> str: ...

    def version(self) -> str: ...

    def run(self, file: Path) -> float: ...


class ClojureRunner(Runner):
    def _run_clojure(args: list[str]):
        cmd = f"{CLJ_CMD} {' '.join(args)}"
        return subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
        )

    def name(self) -> str:
        return "clojure"

    def version(self) -> str:
        result = ClojureRunner._run_clojure(["--version"])
        match = re.search(r"version (.+)", result.stdout)
        return match.group(1)

    def run(self, file: Path) -> float:
        result = ClojureRunner._run_clojure(
            [
                "-Sdeps",
                '\'{:paths ["lib", "vendor/ruuter/src"] :deps {criterium/criterium {:mvn/version "0.4.6"}}}\'',
                "-M",
                str(file),
            ]
        )
        return parse_time_macro(result.stdout)


class BabashkaRunner(Runner):
    def _run_bb(args: list[str]):
        cmd = f"{BB_CMD} {' '.join(args)}"
        return subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
        )

    def name(self) -> str:
        return "babashka"

    def version(self) -> str:
        result = BabashkaRunner._run_bb(["--version"])
        match = re.search(r"babashka v(.+)", result.stdout)
        return match.group(1)

    def run(self, file: Path) -> float:
        result = BabashkaRunner._run_bb(["-cp", "lib:vendor/ruuter/src", str(file)])
        return parse_time_macro(result.stdout)


class JankRunner(Runner):
    def _run_jank(args: list[str]):
        cmd = f"{JANK_CMD} {' '.join(args)}"
        return subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
        )

    def name(self) -> str:
        return "jank"

    def version(self) -> str:
        result = JankRunner._run_jank(["check-health"])
        match = re.search(r"jank version: jank-(.+)", result.stdout)
        return match.group(1)

    def run(self, file: Path) -> float:
        result = JankRunner._run_jank(
            [
                "--module-path",
                "lib:vendor/ruuter/src",
                "-O3",
                *JANK_EAGER_FLAG,
                "run",
                str(file),
            ]
        )
        return parse_time_macro(result.stdout)


class JankNativeRunner(JankRunner):
    """jank running benches/jank-native/<bench>.jank, which put the hot loop
    in C++ through cpp/raw. Benches without a variant are skipped."""

    VARIANT_DIR = Path("benches/jank-native")

    def name(self) -> str:
        return "jank-native"

    def run(self, file: Path) -> float:
        variant = (self.VARIANT_DIR / file.name).with_suffix(".jank")
        if not variant.exists():
            raise SkipBenchmark(f"no {variant}")
        return super().run(variant)


class JoltRunner(Runner):
    def _run_jolt(args: list[str]):
        cmd = f"{JOLT_CMD} {' '.join(args)}"
        return subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
        )

    def name(self) -> str:
        return "jolt"

    def version(self) -> str:
        result = JoltRunner._run_jolt(["--version"])
        match = re.search(r"jolt v(\S+)", result.stdout)
        return match.group(1)

    def run(self, file: Path) -> float:
        # -Scp skips deps.edn resolution. jolt loads lib/harness.jolt ahead
        # of lib/harness.clj.
        result = JoltRunner._run_jolt(["-Scp", "lib:vendor/ruuter/src", str(file)])
        return parse_time_macro(result.stdout)


class JoltNativeRunner(JoltRunner):
    """jolt running benches/jolt-native/<bench>.jolt, which put the hot loop
    in a native region (jolt.native). Benches without a variant are skipped."""

    VARIANT_DIR = Path("benches/jolt-native")

    def name(self) -> str:
        return "jolt-native"

    def run(self, file: Path) -> float:
        variant = (self.VARIANT_DIR / file.name).with_suffix(".jolt")
        if not variant.exists():
            raise SkipBenchmark(f"no {variant}")
        return super().run(variant)


if __name__ == "__main__":
    start_time = datetime.now(timezone.utc)
    print(start_time)

    runners = [
        ClojureRunner(),
        BabashkaRunner(),
        JankRunner(),
        JankNativeRunner(),
        JoltRunner(),
        JoltNativeRunner(),
    ]
    if RUNNERS:
        runners = [r for r in runners if r.name() in RUNNERS]
    benches = list(Path("benches").glob("*.cljc"))

    for bench in benches:
        print()
        print(bench)
        print(20 * "-")

        data_dir = Path(OUTPUT_DIR) / "data"
        output_path = (data_dir / bench.name).with_suffix(".csv")

        with open(output_path, "a") as output_file:
            for runner in runners:
                try:
                    duration = runner.run(bench)
                    duration_ms = 1e3 * duration

                    print(
                        f"{runner.name():<20}{runner.version():<20}\t{duration_ms:.3f}ms"
                    )

                    if not DRYRUN:
                        output_file.write(
                            ",".join(
                                [
                                    str(start_time),
                                    runner.name(),
                                    runner.version(),
                                    str(duration_ms),
                                ]
                            )
                            + "\n"
                        )
                except SkipBenchmark as e:
                    print(f"{runner.name():<20}skipped: {e}")
                except RuntimeError as e:
                    print("Failed to run benchmark, ignoring:", e)
