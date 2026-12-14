#!/bin/bash
# One tmux run per phase from the Spark experiment parent.
set -euo pipefail
candidate=$1
revision=$2
phase=$3
test "$(cat "$candidate/.probe-root")" = "$revision"
s=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts
d=repo/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts
sha256sum "$0" "$s"/{07-stream.py,08-serve.sh} "$candidate/target/release/lunatic-local"
echo "REV $revision"
date -u
if test "$phase" = corpus;then
    sha256sum "$d"/{inputs.json,03-run.py}
    bash "$s/08-serve.sh" "$candidate/target/release" q4 df2 131072 1 --client "$d/03-run.py" corpus penalty
    exit
fi
test "$(cat pre54/.probe-root)" = 2c4b7b6cf90eda04540b6b8c34a2fbb591322d43
sha256sum pre54/target/release/lunatic-local repo/README.md
for label in dense moe flint ink inkdf q4 q4df;do
    mode=plain
    family=${label%df}
    ctx=8192
    case "$family" in q4|ink) ctx=32768 ;; esac
    if [[ $label == *df ]];then mode=df2;fi
    case "$phase" in
        compare)
            r=0
            for tree in pre54 "$candidate" "$candidate" pre54;do
                r=$((r+1))
                echo "BENCH $label $r $tree"
                bash "$s/08-serve.sh" "$tree/target/release" "$family" "$mode" "$ctx" 1 single
                echo "ENDBENCH $label $r $tree"
            done ;;
        features)
            echo "CHECK $label"
            bash "$s/08-serve.sh" "$candidate/target/release" "$family" "$mode" "$ctx" 1 features long
            echo "ENDCHECK $label" ;;
        *) exit 1 ;;
    esac
done
date -u
