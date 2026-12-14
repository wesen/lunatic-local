#!/bin/bash
# Read the installed implementation that computes vLLM prompt log probabilities.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
src=$here/../../../13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/sources/sxuff
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
date -u
grep -E '^  "overlay/.*:vllm/' "$src/scripts/serve.sh"
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python3 -i "$image" - <<'PY'
from importlib.metadata import distribution
from pathlib import Path
import hashlib
dist=distribution("vllm")
print("VERSION",dist.version)
for f in sorted(dist.files):
    if not str(f).startswith("vllm/v1/worker/") or f.suffix!=".py":continue
    p=Path(dist.locate_file(f))
    text=p.read_text()
    if "prompt_logprobs" not in text:continue
    print("SOURCE",f,hashlib.sha256(p.read_bytes()).hexdigest())
    for i,line in enumerate(text.splitlines(),1):
        if "compute_logits(" in line or "compute_logprobs(" in line or "prompt_logprobs(" in line: print(i,line.strip())
PY
date -u
