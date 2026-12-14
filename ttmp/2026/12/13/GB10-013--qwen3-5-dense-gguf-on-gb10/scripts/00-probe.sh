#!/bin/bash
# Identify both CUDA paths without loading weights. All invocations use the isolated tree.
set -euo pipefail
date -u
bin=$1/target/release
ref=/home/manuel/code/wesen/2026-11-21--inkling-small/vendor/llama.cpp
model=weights/dense/Qwen3.5-4B-Q4_K_M.gguf
test -f "$1/.probe-root"
"$bin/lunatic-local" --version
"$bin/lunatic-local" info "$model" --ctx 8192 --slots 1
git -C "$ref" rev-parse HEAD
git -C "$ref" status --short --untracked-files=no |head -40
sha256sum "$bin"/{lunatic-local,perf_qwen35} "$ref/build/bin"/{llama-bench,llama-server}
"$ref/build/bin/llama-bench" --help
"$ref/build/bin/llama-server" --version
"$ref/build/bin/llama-server" --help |grep -E 'jinja|reasoning|chat-template|cache-prompt|--parallel|--port|--host|--ctx-size|--flash-attn|--gpu-layers'
date -u
