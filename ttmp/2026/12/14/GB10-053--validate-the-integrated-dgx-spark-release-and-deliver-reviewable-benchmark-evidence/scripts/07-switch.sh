#!/bin/bash
# On bling, put this script beside lunatic-local and the staged checkpoints.
set -euo pipefail
cd "$(dirname "$0")"
name=${1:-q4}
case "$name" in
  q4) model=q4; port=18672; draft=(--draft "$PWD/draft") ;;
  inkling|Inkling-2-Mini) model=/home/manuel/data/inkling/models/Inkling-2-Mini; port=18673; draft=(--draft "$PWD/df2") ;;
  dense|Qwen3.5-4B) model=dense/Qwen3.5-4B-Q4_K_M.gguf; port=18674; draft=(--no-draft) ;;
  moe|Qwen3.6-35B-A3B) model=moe/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf; port=18675; draft=(--no-draft) ;;
  flint|Flint-v1.1-NVFP4) model=flint/Flint-v1.1-NVFP4.gguf; port=18676; draft=(--no-draft) ;;
  stop) ;;
  *) echo 'Usage: ./switch.sh q4|inkling|dense|moe|flint|stop' >&2;exit 2 ;;
esac
if [[ $name != stop ]];then
    test -x ./lunatic-local && test -e "$model" || { echo "Missing $model or lunatic-local" >&2; exit 1; }
    if [[ ${draft[0]} == --draft ]];then test -d "${draft[1]}";fi
fi
if tmux has-session -t =lunatic-chat 2>/dev/null;then
    pid=$(tmux list-panes -t lunatic-chat -F '#{pane_pid}')
    test "$(readlink "/proc/$pid/exe")" = "$PWD/lunatic-local"
    kill -TERM "$pid"
    while tmux has-session -t =lunatic-chat 2>/dev/null;do sleep 1;done
fi
if [[ $name == stop ]];then exit;fi
host=192.168.0.93
tmux new-session -d -s lunatic-chat -c "$PWD" "$PWD/lunatic-local" serve "$model" "${draft[@]}" \
  --tp 1 --slots 1 --ctx 32768 --reasoning-effort none --host "$host" --port "$port"
echo "Loading $model at http://$host:$port/v1"
until curl -qfs "http://$host:$port/v1/models";do
    tmux has-session -t =lunatic-chat || exit 1
    sleep 1
done
echo
