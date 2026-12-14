#!/bin/bash
# Two distinct interventions. Use the original executables for the HC dispatch experiment.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
mode=$2
test -e "$tree/.probe-root"
test "$(cat gb43-batches.rc)" = 0
date -u
case "$mode" in
   nosplit)
       export Q4_NO_HC_DOWN_SK=1
       for variant in old fixed;do
           grep -F -x "$(sha256sum "$d/probe-$variant")" gb43-batches.log |sha256sum -c
       done
       stem=probe ;;
   forced)
       # Fix the entire third block to the first seven continuations observed
       # on the 64-slot control. Acceptance and state commitment stay live.
       runner="$tree/crates/cuda/src/qwen4_runner.rs"
       test ! -e "$runner.saved43"
       cp "$runner" "$runner.saved43"
       trap 'mv "$runner.saved43" "$runner"; touch "$runner"' EXIT
       for variant in old fixed;do
           if [[ "$variant" == old ]];then cp "$d/old.rs" "$runner";else cp "$runner.saved43" "$runner";fi
           python3 "$d/02-instrument.py" "$runner"
           python3 "$d/04-force.py" "$runner"
           bash "$d/00-build.sh" "$tree" "forced-$variant"
       done
       stem=probe-forced ;;
   *) exit 1 ;;
esac
echo "CONTROL $mode"
args=(--model weights/q4 --draft weights/draft --ctx 2048 --verify-parity)
for slots in 2 8 64;do
    for variant in old fixed;do
        echo "TRIAL $variant $slots 2048"
        LUNATIC_SLOTS=$slots "$d/$stem-$variant" "${args[@]}" --chunk 2048
    done
    echo "TRIAL fixed $slots 64"
    LUNATIC_SLOTS=$slots "$d/$stem-fixed" "${args[@]}" --chunk 64
done
date -u
