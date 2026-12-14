#!/bin/bash
# CPU only. Print the pinned server response contract and model quantization metadata.
set -euo pipefail
date -u
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
docker image inspect "$image" --format '{{.Architecture}} {{.Id}}'
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python3 -i "$image" - <<'PY'
from pathlib import Path
import hashlib
import importlib.metadata as im
d=Path(im.distribution("vllm").locate_file("vllm"))
print(im.version("vllm"))
hits=0
for p in sorted((d/"entrypoints").rglob("*.py")):
    if 'completion' not in str(p.relative_to(d)) or "chat" in str(p.relative_to(d)):
        continue
    lines=p.read_text().splitlines()
    matches=[(i,s) for i,s in enumerate(lines,1) if any(q in s for q in (
        "prompt_logprobs", "return_token_ids", "return_tokens_as_token_ids", "top_logprobs", "add_special_tokens", "token_id:", "prompt_token_ids:",
    ))]
    if not matches:continue
    print(p.relative_to(d),hashlib.sha256(p.read_bytes()).hexdigest())
    for i,s in matches:print(i,s.strip())
    hits+=len(matches)
assert hits
for p in sorted((d/"model_executor/models").glob("*inkling*.py")):
    print(p.name,hashlib.sha256(p.read_bytes()).hexdigest())
    for i,row in enumerate(p.read_text().splitlines(),1):
        if any(k in row for k in ("quant_config=", "quant_config =", "self.lm_head =", "logit_scale", "soft_cap", "softcap", "conv1d", "FusedMoE(")):print(i,row.strip())
PY
python3 - <<'PY'
from pathlib import Path
from collections import Counter
import hashlib,json,struct
root=Path("/home/manuel/data/inkling/models/Inkling-2-Mini")
p=root/"config.json"
d=json.loads(p.read_text())
print("CONFIG",hashlib.sha256(p.read_bytes()).hexdigest())
print("quantization", str(d.get("quantization_config",{}))[:360])
print("MODEL",d.get('model_type'))
q=d.get('text_config',d)
print({k:v for k,v in q.items() if type(v) in (str,int,float,bool)})
p=root/"model-00001-of-00001.safetensors"
with p.open("rb") as f:
    n,=struct.unpack("<Q",f.read(8))
    assert n<p.stat().st_size
    a=json.loads(f.read(n))
print("DTYPES",Counter(z["dtype"] for k,z in a.items() if k!="__metadata__"))
for name,item in a.items():
    if name=="__metadata__":continue
    if any(q in name for q in (".layers.0.",".layers.1.","lm_head","embed_tokens")):
        print(name,item["dtype"],item["shape"])
PY
date -u
