#!/bin/bash
# Use the exact two-order GB10-016 job on the three single-file models.
# Run from the parent of the Spark trees and the staged ticket directory.
set -euo pipefail
tree=$1
revision=$2
test "$(cat "$tree/.probe-root")" = "$revision"
bin="$tree/target/release/lunatic-local"
ref=/home/manuel/code/wesen/2026-11-21--inkling-small/vendor/llama.cpp/build/bin/llama-server
d=$(realpath "$(dirname "$0")")
src=repo/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/14-paired.sh
echo "f134e215b960d619ee8230a6c7fbf608e927394cd29a0c84debff78369b5b1c0  $src" | sha256sum -c -
echo "3a89c272c480d5035ae0a90a91e09b3f4318400c4143643b97c6f0385badd8ba  $ref" | sha256sum -c -
echo RELEASE "$revision"
date -u
sha256sum "$0" "$bin" "$ref" "$d"/{07-stream.py,08-serve.sh}
mkdir -p "$d/.external"
for family in dense moe flint;do
    # The historical runner writes per-launch HTTP and load logs beside itself.
    # Use a fresh directory so all three original trials remain intact.
    work=$(mktemp -d "$d/.external/$family.XXXXXXXX")
    sed 's/ moe / "$2" /' "$src" > "$work/paired.sh"
    bash -n "$work/paired.sh"
    echo BEGINMODEL "$family"
    sha256sum "$work/paired.sh" weights/"$family"/*.gguf
    bash "$work/paired.sh" "$tree" "$family"
    echo ENDMODEL "$family"
done
date -u
