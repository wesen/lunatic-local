#!/bin/bash
# Invoke from the experiment parent. The PID and the unchanged log size come from the observation.
set -euo pipefail
p=$1
expected_bytes=$2
case "$(readlink "/proc/$p/exe")" in
  "$PWD"/fix54/target/debug/build/cuda/*/out/pp_qwen4_parity-*) ;;
  *) echo "different process";exit 1;;
esac
date -u
readlink "/proc/$p/exe"
ps -T -p "$p" -o pid,tid,comm,etime,time,stat,wchan:27
stat -c '%y %s' gb54-retest.log
tail -5 gb54-retest.log
nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.current.sm --format=csv
test "$(stat -c %s gb54-retest.log)" = "$expected_bytes"
test ! -e gb54-retest.rc
# End only the stalled disposable test child. Cargo --no-fail-fast continues the other targets.
kill -TERM "$p"
date -u
