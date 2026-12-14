#!/bin/bash
# Checkpoint header and packaged source manifest. No accelerator and no network.
set -euo pipefail
date -u
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
  --entrypoint python3 -i "$image" - <<'PY'
from pathlib import Path
from importlib import metadata
import hashlib
for name in ("torch","safetensors","transformers","vllm","triton"):
    package=metadata.distribution(name)
    print("VERSION",name,package.version)
    for f in sorted(package.files or []):
        if "inkling" not in f.as_posix().lower() or f.suffix!=".py":continue
        p=Path(package.locate_file(f))
        print("FILE",f,hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_size)
PY
python3 - <<'PY'
from pathlib import Path
import json,struct
root=Path("/home/manuel/data/inkling/models/Inkling-2-Mini")
print("CONFIG",json.dumps(json.loads((root/"config.json").read_text()),sort_keys=True))
p=root/"model-00001-of-00001.safetensors"
with p.open("rb") as f:
    n,=struct.unpack("<Q",f.read(8))
    assert n<p.stat().st_size
    a=json.loads(f.read(n))
for name,item in sorted(a.items()):
    if name.startswith("model.visual") or name=="__metadata__":continue
    if '.layers.' not in name or '.layers.0.' in name or '.layers.23.' in name:
        print("TENSOR",name,item["dtype"],item["shape"])
PY
date -u
