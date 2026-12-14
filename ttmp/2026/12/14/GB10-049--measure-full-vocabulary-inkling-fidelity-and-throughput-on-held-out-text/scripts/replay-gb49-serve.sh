#!/bin/bash
# Reproduce the published GB10 DFlash2 settings with a private IPC namespace and no network.
# Usage from the Spark workspace parent: bash repo/.../03-vllm.sh run-name [head mode] [body mode]
set -euo pipefail
date -u
root=$PWD
here=$(realpath "$(dirname "$0")")
origin=$here/../../../13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts
sx=$origin/sources/sxuff
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
model=/home/manuel/data/inkling/models/Inkling-2-Mini
run=$1
head=${2:-int4_g128}
body=${3:-int8}
[[ "$run" =~ ^[a-z0-9-]+$ ]]
mkdir -p "$here/runs"
bench="$here/runs/$run"
mkdir "$bench"
cp "$here/03-client.py" "$here/00-ids.json" "$bench/"
sha256sum "$bench"/*
echo "8fade4ca08557f2a76dd914285ac84e821c5354810054bf77ffe8cb3c2e44780  $sx/scripts/serve.sh" | sha256sum -c -
mounts=()
mapfile -t entries < <(sed -n '/^DFLASH2_OVERLAY=(/,/^)/p' "$sx/scripts/serve.sh" | grep -E '^  "overlay/' | tr -d ' "')
test "${#entries[@]}" = 6
for entry in "${entries[@]}"; do
    IFS=: read -r file dest want <<<"$entry"
    [[ "$file" = overlay/* && "$dest" = vllm/*.py && "$file" != *..* && "$dest" != *..* ]]
    echo "$want  $sx/$file" | sha256sum -c -
    mounts+=(--mount "type=bind,src=$sx/$file,dst=/usr/local/lib/python3.14/dist-packages/$dest,readonly")
done
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
docker image inspect "$image" --format '{{.Id}} {{.Architecture}}'
echo "head=$head body=$body"
server=$(docker run -d --rm --pull=never --name "gb10-049-$run" \
    --gpus all --network none --ipc private --shm-size 8g --init \
    --memory 104g --memory-swap 104g --ulimit memlock=-1 --ulimit core=0 \
    --cap-drop ALL --security-opt no-new-privileges \
    --mount "type=bind,src=$model,dst=/model,readonly" \
    --mount "type=bind,src=$root/df2,dst=/draft,readonly" \
    --mount "type=bind,src=$bench,dst=/bench,readonly" \
    "${mounts[@]}" \
    -e MAX_JOBS=4 -e NVCC_THREADS=2 -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e XDG_CACHE_HOME=/tmp/cache -e HF_HOME=/tmp/cache/hf -e TORCHINDUCTOR_CACHE_DIR=/tmp/cache/inductor \
    -e TRITON_CACHE_DIR=/tmp/cache/triton -e CUDA_CACHE_PATH=/tmp/cache/cuda \
    -e FLASHINFER_WORKSPACE_BASE=/tmp/cache -e VLLM_CACHE_ROOT=/tmp/cache/vllm \
    -e DFLASH2_HEAD_QUANT="$head" -e DFLASH2_BODY_QUANT="$body" \
    -e DFLASH2_SKIP_EXPIRED_CTX=1 -e DFLASH2_FUSED_OPS=1 \
    --entrypoint vllm "$image" serve /model --served-model-name thinkingmachines/Inkling-2-Mini \
    --tensor-parallel-size 1 --dtype bfloat16 --max-model-len 262144 --max-num-seqs 8 \
    --max-num-batched-tokens 4096 --reasoning-parser inkling --enable-auto-tool-choice \
    --tool-call-parser inkling --limit-mm-per-prompt '{"image":262144,"video":0}' \
    --skip-mm-profiling --safetensors-load-strategy eager --host 127.0.0.1 --port 18671 \
    --moe-backend humming --gpu-memory-utilization 0.65)
printf 'Container %s\n' "$server"
docker logs -f "$server" > "$bench/server.log" 2>&1 &
log_pid=$!
cleanup_gb9() {
    docker stop -t 30 "$server" >/dev/null 2>&1 || true
    wait "$log_pid" || true
    date -u
}
trap cleanup_gb9 EXIT
# 600 two-second attempts matches the upstream client readiness allowance.
for i in $(seq 1 600); do
    if ! docker inspect --format '{{.State.Running}}' "$server" 2>/dev/null |grep -q true; then
        tail -20 "$bench/server.log"
        exit 1
    fi
    if docker exec "$server" python3 -c 'import urllib.request; assert urllib.request.urlopen("http://127.0.0.1:18671/health",timeout=5).status==200' 2>/dev/null; then
        break
    fi
    sleep 2
done
date -u
docker exec "$server" python3 -u /bench/03-client.py ordinary
