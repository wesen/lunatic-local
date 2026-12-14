#!/bin/bash
# Resolve public checkpoint versions and collect metadata, never execute repository code.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
out=$here/sources
mkdir -p "$out"
date -u
df -B1 . |tail -1
nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv
curl --version |head -1
for pair in q4=RadixArk/Qwen4-35B-A3B-NVFP4 draft=RadixArk/Qwen4-35B-A3B-Dflash2 \
            dense=unsloth/Qwen3.5-4B-GGUF moe=unsloth/Qwen3.6-35B-A3B-GGUF \
            flint=ggml-org/Flint-v1.1-GGUF q4gg=unsloth/Qwen4-35B-A3B-GGUF; do
    key=${pair%%=*}
    model=${pair#*=}
    url="https://huggingface.co/api/models/$model?blobs=true"
    echo "$key $url"
    if ! curl -qfsSL --retry 2 "$url" -o "$out/$key.json"; then echo "unavailable $key"; continue; fi
    python3 - "$out/$key.json" "$key" <<'PY'
from pathlib import Path
import json,sys
d=json.loads(Path(sys.argv[1]).read_text())
key=sys.argv[2]
print(d["id"],d["sha"],d.get("gated"),d.get("cardData",{}).get("license"))
print("total files",len(d['siblings']))
for f in d['siblings']:
    p=f["rfilename"]
    if key in ["draft","q4"] or any(s in p for s in ["Q4_K_M","IQ4_XS","NVFP4",".safetensors"]):
        print(p,f.get("size"),f.get("lfs",{}).get("sha256",f.get("blobId","")))
PY
done
date -u
