#!/bin/bash
# Tests of two previously started release builds. Serialize all GPU work with the initial plain control.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
wait_job() {
    local job=$1
    while tmux has-session -t "=$job" 2>/dev/null; do sleep 2; done
    grep -qx 0 "$job.rc"
}
wait_job gb4-plain
wait_job gb4-release
bash "$here/16-eval.sh" probe >gb4-global-cli.log 2>&1
bash "$here/15-serve.sh" probe/target/release dspark >gb4-global-http.log 2>&1
wait_job gb4-exact
bash "$here/16-eval.sh" rows >gb4-exact-cli.log 2>&1
id=0
for mode in plain dspark dspark plain; do
    # Keep separate files even when the configuration repeats.
    index=$(printf '%02d' "$(( id + 1 ))")
    id=$(( id + 1 ))
    echo "TRIAL $index $mode"
    bash "$here/15-serve.sh" rows/target/release "$mode" >"gb4-abba-$index-$mode.log" 2>&1
done
date -u
