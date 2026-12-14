#!/usr/bin/env bash
# Run at the root of a fresh Spark checkout of 3b3fc97 before development.
set -euo pipefail
model=/home/manuel/data/inkling/models/Inkling-2-Mini
draft=https://huggingface.co/incoai/Inkling-2-Mini-DFlash2
rev=4f9088ea66c21f2b99ed657d1941c306b03e84d2
date -Iseconds
git rev-parse HEAD
/home/manuel/.cargo/bin/rustc -Vv
/usr/local/cuda/bin/nvcc -V
nvidia-smi --query-gpu=name,driver_version,utilization.gpu --format=csv
cat "$model/config.json"
echo "$draft $rev"
curl -fsSL "$draft/raw/$rev/config.json"
# Only parse the header. No execution of model repository code.
curl -fsSL --range 0-65535 "$draft/resolve/$rev/model.safetensors" | python3 -c '
import json, sys, struct
f = sys.stdin.buffer
n = struct.unpack("<Q", f.read(8))[0]
data = json.loads(f.read(n))
print("header bytes", n, "entries", len(data))
for key, info in sorted(data.items()):
    print(key, info.get("shape"), info.get("dtype"))
while f.read(65536):
    pass'
curl -fsSL "$draft/raw/$rev/sglang_inkling_dflash2.py" | sha256sum
( cd "$model" && sha256sum config.json tokenizer.json model.safetensors.index.json )
date -Iseconds
