#!/bin/bash
# After 6e08dfd force both paths on exactly the same two slots. Use the original 16-step eager probe.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
date -u
bash "$here/01-build.sh" "$tree" base
for no_graph in 0 1;do
    for mode in greedy sample;do
        flags=()
        if test "$mode" = sample;then flags=(--verify-sampled);fi
        echo "CONTROL $no_graph $mode"
        LUNATIC_SLOTS=2 Q4_NO_GRAPH=$no_graph "$here/probe-base" --model weights/q4 --draft weights/draft \
           --ctx 8192 --chunk 4096 --no-draft --verify-parity --iters 16 --short "${flags[@]}"
    done
done
date -u
