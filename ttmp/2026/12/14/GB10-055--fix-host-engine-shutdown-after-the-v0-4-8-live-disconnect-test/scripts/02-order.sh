#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
case "$1" in
    upstream) cd "$d/.external/upstream";;
    fixed) ;;
    *) exit 1 ;;
esac
p=target/debug/deps/pure-4cb2833cd8386cad
date -u
sha256sum "$p" crates/{serve/src/lib,vk/src/pipe,vk/src/device}.rs
gdb -nx --batch -iex 'set auto-load off' -iex 'set debuginfod enabled off' \
    -x "$d/02-order.gdb" --args "$p" issue27_live_http_qwen4_messages_and_tcp_disconnect_cancels_generation \
    --exact --test-threads=1 --nocapture
date -u
