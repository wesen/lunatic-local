#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
bundle=$(realpath "$1/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json")
tree=$1
shift
(
    cd "$tree"
    test -f .probe-root
    runner=crates/cuda/src/qwen4_runner.rs
    cli=crates/cli/src/bin/perf_qwen4_cuda.rs
    sha256sum "$runner" "$cli" "$bundle"
    test ! -e "$cli.wide" && test ! -e "$runner.wide"
    cp "$runner" "$runner.wide"
    cp "$cli" "$cli.wide"
    trap 'mv "$runner.wide" "$runner"; mv "$cli.wide" "$cli"; touch "$runner" "$cli"' EXIT
    python3 "$here/08-wide.py" "$bundle"
    sha256sum "$runner" "$cli"
    export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
    /home/manuel/.cargo/bin/cargo build -p lunatic-local --locked --no-default-features --features cuda --bin perf_qwen4_cuda
    cp target/debug/perf_qwen4_cuda "$here/wide"
    sha256sum "$here/wide"
)
for mode in "$@"; do
    date -u
    echo "MODE $mode"
    args=(--model weights/q4 --draft weights/draft --ctx 16384 --chunk 4096 --verify-parity)
    rc=0
    case $mode in
        baseline) "$here/wide" "${args[@]}" --iters 8192 || rc=$? ;;
        w8) Q4_NO_W16=1 "$here/wide" "${args[@]}" --iters 8192 || rc=$? ;;
        eager) Q4_NO_GRAPH=1 "$here/wide" "${args[@]}" --iters 128 || rc=$? ;;
        *) exit 2 ;;
    esac
    echo "STATUS $mode $rc"
done
date -u
