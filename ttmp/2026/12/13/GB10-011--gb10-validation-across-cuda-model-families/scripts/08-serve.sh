#!/bin/bash
# From the Spark parent. All long-lived child processes stay in this job's tmux session.
# 08-serve.sh <tree/target/release> <family> <plain|df2|llama> <ctx> <slots> <suite>...
set -euo pipefail
here=$(realpath "$(dirname "$0")")
bin=$1
family=$2
mode=$3
ctx=$4
slots=$5
shift 5
port=18671
date -u
case "$family" in
    dense) model=weights/dense/Qwen3.5-4B-Q4_K_M.gguf ;;
    moe) model=weights/moe/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf ;;
    flint) model=weights/flint/Flint-v1.1-NVFP4.gguf ;;
    q4) model=weights/q4; draft=weights/draft ;;
    ink) model=/home/manuel/data/inkling/models/Inkling-2-Mini; draft=df2 ;;
    *) exit 1 ;;
esac
test -e "$model"
echo "RUN $family $mode $ctx $slots $*"
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
sha256sum "$bin/lunatic-local" "$here"/{07-stream.py,08-serve.sh}
"$bin/lunatic-local" --version
"$bin/lunatic-local" serve --help |grep -E -- '--host |--port |--slots |--draft |--reasoning-effort '
if test -f "$model"; then
    "$bin/lunatic-local" info "$model" --ctx "$ctx" --slots "$slots" --tp 1
    stat -c '%s %n' "$model"
else
    "$bin/lunatic-local" info "$model" --ctx "$ctx" --slots "$slots" || echo "info requires GGUF. Using the matching native load probe."
    sha256sum "$model/config.json" "$draft/config.json"
fi
python3 - "$port" <<'PY'
import socket,sys,time
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    s.bind(("127.0.0.1",int(sys.argv[1])))
    print("BOUND", time.monotonic_ns())
PY
case "$mode" in
    plain|df2)
        flags=(--no-draft)
        if [[ "$mode" == df2 ]]; then flags=(--draft "$draft"); fi
        server=("$bin/lunatic-local" serve "$model" --tp 1 --slots "$slots" --ctx "$ctx"
            --reasoning-effort none "${flags[@]}")
        ;;
    llama)
        ref=/home/manuel/code/wesen/2026-11-21--inkling-small/vendor/llama.cpp/build/bin/llama-server
        sha256sum "$ref"
        server=("$ref" -m "$model" -c "$ctx" -np "$slots" -fa on --reasoning off --no-cache-prompt)
        ;;
    *) exit 1 ;;
esac
echo "COMMAND ${server[*]} --host 127.0.0.1 --port $port"
INK_LOG_SPEC=1 "${server[@]}" --host 127.0.0.1 --port "$port" &
pid=$!
cleanup_server() {
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" || true
    date -u
}
trap cleanup_server EXIT
until curl -fsS "http://127.0.0.1:$port/v1/models" 2>/dev/null; do
    kill -0 "$pid" || exit 1
    sleep 1
done
echo
python3 -c 'import time; print("READY",time.monotonic_ns())'
if [[ "$1" == --client ]]; then
    client=$2
    shift 2
    sha256sum "$client"
    if [[ "${1:-}" == --with-server-pid ]]; then
        shift
        set -- "$pid" "$@"
    fi
    python3 -u "$client" "$port" "$@"
else
    for suite in "$@"; do
        python3 -u "$here/07-stream.py" "$port" "$suite"
    done
fi
date -u
