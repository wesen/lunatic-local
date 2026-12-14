#!/bin/bash
# Run in the parent of the isolated builds. For instance, 15-serve.sh rows/target/release dspark
set -euo pipefail
here=$(realpath "$(dirname "$0")")
bin=$1/lunatic-local
mode=$2
shift 2
client=$here/14-http.py
if [[ ${1:-} == --client ]]; then
    client=$2
    shift 2
fi
model=/home/manuel/data/inkling/models/Inkling-2-Mini
port=18671
date -u
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
sha256sum "$bin" "$model/config.json" "$model/tokenizer.json"
"$bin" --version
case "$mode" in
plain) args=(--no-draft) ;;
dspark) args=() ;;
df2) args=(--draft "$PWD/df2") ;;
*) exit 1 ;;
esac
# info parses GGUF only. This is the previously tested native safetensors path and capacity.
# Check that no other listener owns our port. Do not interrupt unrelated servers.
python3 - "$port" <<'PY'
import socket,sys,time
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    s.bind(("127.0.0.1",int(sys.argv[1])))
print("Clock probe", time.monotonic_ns())
PY
ref=$here/14-prompts.source
if ! test -f "$ref"; then
    curl -fsSL --retry 3 https://raw.githubusercontent.com/sxuff/inkling-2-mini-spark/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py -o "$ref"
fi
sha256sum "$ref"
printf 'START mode=%s binary=%s\n' "$mode" "$bin"
INK_LOG_SPEC=1 "$bin" serve "$model" --host 127.0.0.1 --port "$port" --ctx 32768 --slots 1 --tp 1 "${args[@]}" "$@" &
pid=$!
trap 'kill -TERM "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
until curl -fsS "http://127.0.0.1:$port/v1/models" 2>/dev/null; do
    kill -0 "$pid" || exit 1
    sleep 1
done
echo
python3 "$client" "$port" "$ref"
kill -TERM "$pid" 2>/dev/null || true
wait "$pid" || true
trap - EXIT
date -u
