#!/usr/bin/env bash
# Run once in a fresh private sibling of q4/ and draft/. See 03-runbook.md.
set -euo pipefail
umask 077
study=(ttmp/2026/12/19/DC-010*/scripts)
count=(ttmp/2026/12/20/DC-024*/scripts)
mkdir gaps counting typed
cp "${study[0]}"/{00-run.sh,01-intervals.py,02-bound.py} .
sha256sum perf_qwen4_cuda target/release/lunatic-local "${count[0]}"/{05-live.json,06-live.py} > identities.txt
# 00-run.sh expects q4/ and draft/ immediately above the working directory.
bash 00-run.sh > gaps/results.txt 2> gaps/profile.log
mv graphs.txt direct.txt profiled.txt intervals.jsonl gaps/
for mode in graph direct; do
    python3 -B "${count[0]}/06-live.py" "$mode" > "counting/$mode.jsonl" 2> "counting/$mode.log"
done
for mode in mixed relay replay; do
    python3 -B 05-typed.py "$mode" > "$mode.jsonl" 2> "typed/$mode.log"
done
mv mixed.jsonl relay.jsonl replay.jsonl typed/
