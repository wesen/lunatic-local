#!/bin/bash
set -euo pipefail
v=repo/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/00-vocab.py
sha256sum "$v"
for model in weights/dense/Qwen3.5-4B-Q4_K_M.gguf weights/moe/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf;do
    date -u
    echo MODEL "$model"
    python3 "$v" /home/manuel/code/wesen/2026-11-21--inkling-small/vendor/llama.cpp "$model"
done
