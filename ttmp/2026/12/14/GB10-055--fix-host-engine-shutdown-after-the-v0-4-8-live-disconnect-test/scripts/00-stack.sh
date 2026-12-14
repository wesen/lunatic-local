#!/bin/bash
# Run only the new upstream loopback test. Omit arguments and unrelated threads from the stack.
set -euo pipefail
date -u
git rev-parse HEAD
p=target/debug/deps/pure-4cb2833cd8386cad
sha256sum "$p"
name=issue27_live_http_qwen4_messages_and_tcp_disconnect_cancels_generation
"$p" --list |grep -F "$name: test"
gdb -nx --batch -iex 'set auto-load off' -iex 'set debuginfod enabled off' \
    -ex 'set print thread-events off' -ex 'set print frame-arguments none' \
    -ex 'run' -ex 'bt' --args "$p" "$name" --exact --test-threads=1 --nocapture
date -u
