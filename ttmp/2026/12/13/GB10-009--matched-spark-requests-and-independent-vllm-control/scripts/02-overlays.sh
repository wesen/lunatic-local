#!/bin/bash
# Run on the workstation. Extract only the six files in the published DFlash2 overlay.
# Send them to a fresh ticket-local directory on the Spark. Never run the upstream server script.
set -euo pipefail
rev=8a4ed98b6b6d8e493adb569640194b4a36c5c4a2
cd /home/manuel/code/others/llms/inkling-2-mini-spark
base=$1/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/sources/sxuff
[[ "$1" =~ ^/tmp/lunatic-gb10-dev\.[a-zA-Z0-9]+/repo$ ]]
git show "$rev:scripts/serve.sh" | sed -n '/^DFLASH2_OVERLAY=(/,/^)/p' | grep -E '^  "overlay/' | tr -d ' "' > /dev/null
mapfile -t entries < <(git show "$rev:scripts/serve.sh" | sed -n '/^DFLASH2_OVERLAY=(/,/^)/p' | grep -E '^  "overlay/' | tr -d ' "')
files=()
for record in "${entries[@]}"; do
    IFS=: read -r file dest want <<<"$record"
    [[ "$file" = overlay/* && "$dest" = vllm/*.py && "$file" != *..* && "$dest" != *..* ]]
    sha=$(git show "$rev:$file"|sha256sum|cut -d' ' -f1)
    test "$sha" = "$want"
    echo "$record"
    files+=("$file")
done
test "${#files[@]}" = 6
ssh manuel@bling.local "mkdir -p '$base'"
git archive "$rev" scripts/serve.sh "${files[@]}" | ssh manuel@bling.local "cd '$base' && tar -xf - && sha256sum scripts/serve.sh && find overlay -type f |sort |xargs sha256sum"
