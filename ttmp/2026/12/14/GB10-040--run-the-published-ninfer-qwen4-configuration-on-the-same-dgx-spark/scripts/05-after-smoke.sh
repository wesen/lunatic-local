#!/bin/bash
# A second tmux window of gb40-smoke. Successor jobs wait for this session to exit.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
while ! test -s gb40-smoke.rc;do
    tmux list-windows -t gb40-smoke -F '#{window_name}'|grep -qvx sat || exit 1
    sleep 1
done
test "$(cat gb40-smoke.rc)" = 0
bash "$here/05-run.sh" saturation sat
