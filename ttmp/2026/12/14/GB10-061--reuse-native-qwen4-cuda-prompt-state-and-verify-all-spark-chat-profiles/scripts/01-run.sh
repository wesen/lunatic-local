#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
bin=$(realpath "$1")
shift
cd /home/manuel/data/lunatic-spark
sha256sum "$bin" "$d"/01-{matrix.py,run.sh}
port=18677
url=http://127.0.0.1:$port
for profile in "$@";do
    echo PROFILE "$profile";date -u
    case "$profile" in
    active) python3 -u "$d/01-matrix.py" http://192.168.0.93:18672; continue ;;
    q4) args=(q4 --draft "$PWD/draft") ;;
    inkling) args=(/home/manuel/data/inkling/models/Inkling-2-Mini --draft "$PWD/df2") ;;
    dense|moe|flint) args=("$profile"/*.gguf --no-draft) ;;
    *) exit 1 ;;
    esac
    "$bin" serve "${args[@]}" --tp 1 --slots 1 --ctx 32768 --reasoning-effort none --host 127.0.0.1 --port "$port" &
    pid=$!
    cleanup(){ kill -TERM "$pid" 2>/dev/null || true; wait "$pid" || true; }
    trap cleanup EXIT
    until curl -qfs "$url/v1/models" >/dev/null;do kill -0 "$pid";sleep 1;done
    python3 -u "$d/01-matrix.py" "$url"
    cleanup
    trap - EXIT
    date -u
done
