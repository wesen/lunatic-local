#!/bin/bash
# Reuse GB10-022's client. Bound NInfer's resident pool on a shared-memory Spark.
set -euo pipefail
test -f slim/.probe-root
# Independent arithmetic and answer checks run before the local NInfer server.
for name in gb40-transfer gb46-math gb48-draft gb47-direct gb47-draft gb47-ordinary gb47-spec gb36-repeat;do
    while tmux has-session -t "=$name" 2>/dev/null;do sleep 1;done
done
d=$(realpath "$(dirname "$0")")
client=repo/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/03-run.py
shared=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py
bin=$d/.external/ninfer/build/dgx-spark-134/apps/ninfer-serve
model=weights/ninfer/qwen4_35b_a3b.ninfer
lib=$d/.external/deps/usr/lib/aarch64-linux-gnu
export LD_LIBRARY_PATH="$lib:$d/.external/cuda134/usr/local/cuda-13.4/lib64"
test "$(cat gb40-build.rc)" = 0 && test "$(cat gb40-fetch.rc)" = 0 || exit 1
test "$(stat -c %s "$model")" = 34205682944
grep -Eq '^(OK|EXISTS) e9a56be3a40a0976a3cb1a6fe9d9bffcd8da44afcf72d96daeed51f5e1854d85' gb40-fetch.log
port=18671
suite=$1
tag=$2
case "$suite" in
    smoke|saturation|scenarios) ctx=16384 ;;
    corpus) ctx=131072 ;;
    *) exit 2 ;;
esac
mkdir -p "$d/.external/trials"
trial=$d/.external/trials/$tag
mkdir "$trial"
date -u
sha256sum "$bin" "$client" "$shared"
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
python3 - "$port" <<'PY'
import socket,sys
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    s.bind(("127.0.0.1",int(sys.argv[1])))
PY
args=("$model" --host 127.0.0.1 --port "$port" --model-id q4
    --max-context "$ctx" --max-concurrency 1 --context-capacity 2GiB --memory-headroom 1GiB
    --host-cache-capacity 0B --no-prefix-reuse --no-vision --cuda-graph --gpu-timing
    --spec dflash2 --draft-tokens 7 --spec-length-policy adaptive --proposal-head optimized
    --kv-dtype fp8 --linear-state-dtype fp32 --ple-placement auto --prefill-chunk 4096
    --request-log-jsonl "$trial/requests.jsonl")
printf 'CMD %q' "$bin"
printf ' %q' "${args[@]}"
printf '\n'
"$bin" "${args[@]}" >"$trial/server.log" 2>&1 &
pid=$!
close(){
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" || true
    date -u
}
trap close EXIT
until curl -qfsS "http://127.0.0.1:$port/v1/models" >"$trial/models.json" 2>/dev/null; do
    if ! kill -0 "$pid" 2>/dev/null; then
        echo "Server failed before readiness"
        exit 1
    fi
    sleep 1
done
cat "$trial/models.json"
echo
python3 -u "$client" "$port" "$suite" penalty
close
trap - EXIT
# Retain timing, counts and speculation only. Omit configuration and request logs.
python3 - "$trial/requests.jsonl" <<'PY'
from pathlib import Path
import json,sys
for line in Path(sys.argv[1]).open():
    if '"request_done"' in line:
        item=json.loads(line)
        print("OBS",json.dumps({k:item[k] for k in ("result","timings_seconds","speculative") if k in item},separators=(",",":")))
PY
date -u
