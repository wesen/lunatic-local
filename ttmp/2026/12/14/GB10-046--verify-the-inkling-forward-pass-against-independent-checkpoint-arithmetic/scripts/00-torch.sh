#!/bin/bash
# Read only installed modeling sources, never weights, into this ignored study directory.
set -euo pipefail
date -u
d=$(realpath "$(dirname "$0")")
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
model=/home/manuel/data/inkling/models/Inkling-2-Mini
mkdir -p "$d/.external"
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python3 -i "$image" - <<'PY' | tar -x -C "$d/.external" -f -
from pathlib import Path
import sys,tarfile
from importlib.metadata import distribution
with tarfile.open(fileobj=sys.stdout.buffer,mode="w|") as out:
    for package in ("transformers","vllm"):
        dist=distribution(package)
        for f in sorted(dist.files):
            if f.suffix!=".py":continue
            if (str(f).startswith("transformers/models/inkling2/") or
                str(f).startswith("vllm/models/inkling2/nvidia/") or
                (package=="transformers" and ("modelopt" in str(f) or "inkling" in f.name and "conversion" in str(f)))):
                assert f.is_relative_to(package) and ".." not in f.parts
                p=Path(dist.locate_file(f))
                assert p.is_file() and not p.is_symlink()
                out.add(p,arcname=str(f),recursive=False)
PY
(cd "$d/.external";find . -name '*.py' -type f -print0 |sort -z|xargs -0 sha256sum)
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
    --mount "type=bind,src=$model,dst=/model,readonly" -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    --entrypoint python3 -i "$image" - <<'PY'
from transformers import AutoConfig
from transformers.models.inkling2 import modeling_inkling2 as m
from safetensors import safe_open
import torch
import json
print("CLASSES",sorted(x for x in dir(m) if x.startswith("Inkling")))
with safe_open("/model/model-00001-of-00001.safetensors",framework="pt",device="cpu") as f:
    print("SAFETENSORS",len(f.keys()),f.get_tensor("model.llm.layers.0.mlp.gate.bias")[:2])
print("FORMAT",torch.float8_e4m3fn,torch.tensor([56],dtype=torch.uint8).view(torch.float8_e4m3fn).float())
cfg=AutoConfig.from_pretrained("/model",trust_remote_code=False,local_files_only=True)
print("HF_AUTO_CONFIG",cfg.__class__.__name__,cfg.text_config.__class__.__name__)
PY
date -u
