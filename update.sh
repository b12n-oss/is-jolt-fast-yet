#!/usr/bin/env bash

set -eu

RUN=false
DRYRUN=false
PUBLISH=false
LOCAL=false
JANK_SOURCE="git+https://github.com/jank-lang/jank"
JOLT_SOURCE="github:jolt-lang/jolt"

usage() {
	echo "Usage: $0 [OPTIONS]"
	echo "  --run           Run the benchmarks (default: false)"
	echo "  --dryrun        Do not append results to file, just print them"
	echo "  --publish       Publish to git (default: false)"
	echo "  --source <name> Specify the jank git source (default: git+https://github.com/jank-lang/jank)"
	echo "  --jolt-source <name>"
	echo "                  Specify the jolt flake source (default: github:jolt-lang/jolt)"
	echo "  --local         Use clj, bb, jank and jolt from PATH instead of nix"
	echo "  --only <names>  Comma-separated runners to run, e.g. jolt,clojure (default: all)"
	echo "  --help          Display this help message"
	exit 1
}

# Parse command-line arguments
while [[ $# -gt 0 ]]; do
	case $1 in
	--run)
		RUN=true
		shift
		;;
	--dryrun)
		DRYRUN=true
		shift
		;;
	--publish)
		PUBLISH=true
		shift
		;;
	--source)
		if [[ -n "$2" && "$2" != -* ]]; then
			JANK_SOURCE="$2"
			shift 2
		else
			echo "Error: --source requires a value."
			exit 1
		fi
		;;
	--jolt-source)
		if [[ -n "${2:-}" && "$2" != -* ]]; then
			JOLT_SOURCE="$2"
			shift 2
		else
			echo "Error: --jolt-source requires a value."
			exit 1
		fi
		;;
	--local)
		LOCAL=true
		shift
		;;
	--only)
		if [[ -n "${2:-}" && "$2" != -* ]]; then
			export IJFY_RUNNERS="$2"
			shift 2
		else
			echo "Error: --only requires a value."
			exit 1
		fi
		;;
	-h | --help)
		usage
		;;
	*)
		echo "Unknown option: $1"
		usage
		;;
	esac
done

export IJFY_DRYRUN="$DRYRUN"

if [ "$LOCAL" = true ]; then
	export IJFY_CLJ_CMD="clj"
	export IJFY_BB_CMD="bb"
	export IJFY_JANK_CMD="jank"
	export IJFY_JOLT_CMD="jolt"
	# Older jank releases spell the eager-JIT flag "--eagerness eager".
	if command -v jank >/dev/null && jank --help 2>&1 | grep -q -- "--eagerness"; then
		export IJFY_JANK_EAGER_FLAG="--eagerness eager"
	fi
else
	export IJFY_CLJ_CMD="nix run --offline github:NixOS/nixpkgs/nixos-unstable#clojure --"
	export IJFY_BB_CMD="nix run --offline github:NixOS/nixpkgs/nixos-unstable#babashka --"
	export IJFY_JANK_CMD="nix run --offline $JANK_SOURCE --"
	export IJFY_JOLT_CMD="nix run --offline $JOLT_SOURCE --"
fi

export IJFY_OUTPUT_DIR="gh-pages-checkout"
export IJFY_DATA_DIR="$IJFY_OUTPUT_DIR/data"
mkdir -p $IJFY_OUTPUT_DIR $IJFY_DATA_DIR

if [ "$RUN" = true ] && [ "$LOCAL" = false ]; then
    # Refresh the runtime versions in our nix cache
    NIX_BUILD_FLAGS="--extra-substituters https://jank-lang.cachix.org \
        --extra-trusted-public-keys jank-lang.cachix.org-1:iLjYBD9b/v1D6FxUByF976x3BQ/AJGsQL1Rm49Sw7Fg="

    echo "Populating nix cache with language runtimes"
    nix build $NIX_BUILD_FLAGS --refresh \
        github:NixOS/nixpkgs/nixos-unstable#clojure \
        github:NixOS/nixpkgs/nixos-unstable#babashka \
        $JANK_SOURCE \
        $JOLT_SOURCE
fi

if [ "$RUN" = true ]; then
    # Clear jank cache before running
    rm -rf $HOME/.cache/jank

	echo "Running benchmarks..."
	python3 harness.py
fi

if [ "$DRYRUN" = false ]; then
    # Outside nix, give quarto a Python with the page's packages. A
    # QUARTO_PYTHON already set wins.
    if [ "$LOCAL" = true ] && [ -z "${QUARTO_PYTHON:-}" ]; then
        RENDER_VENV=".venv-render"
        if ! command -v uv >/dev/null; then
            echo "Error: rendering with --local needs uv, or QUARTO_PYTHON set to a"
            echo "Python with the packages in render-requirements.txt."
            exit 1
        fi
        if [ ! -x "$RENDER_VENV/bin/python" ]; then
            echo "Creating $RENDER_VENV for rendering"
            uv venv -q "$RENDER_VENV"
        fi
        uv pip install -q -p "$RENDER_VENV/bin/python" -r render-requirements.txt
        export QUARTO_PYTHON="$PWD/$RENDER_VENV/bin/python"
    fi

    echo "Rendering website to $IJFY_OUTPUT_DIR"
    quarto render index.qmd --output-dir $IJFY_OUTPUT_DIR --no-clean
fi

if [ "$PUBLISH" = true ]; then
	echo "Publishing to gh-pages"

	pushd $IJFY_OUTPUT_DIR
	git add -f index.html data/*.csv
	git commit --author "Automation <fake@example.com>" -m "Update $(date -u)"
	git push origin gh-pages
	popd
fi
