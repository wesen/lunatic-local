#!/bin/bash
set -eu
curl -fsS https://raw.githubusercontent.com/sxuff/inkling-2-mini-spark/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py -o ref.py
model=/home/manuel/data/inkling/models/Inkling-2-Mini
bin=repo/target/debug/lunatic-local
INK_LOG_SPEC=1 "$bin" serve "$model" --host 127.0.0.1 --port 18671 --ctx 32768 --slots 1 --tp 1 >serve.log 2>&1 &
pid=$!
trap 'kill -TERM "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
until curl -fsS http://127.0.0.1:18671/v1/models 2>/dev/null; do
    kill -0 "$pid" || exit 1
    sleep 1
done
echo
python3 08-stream.py
