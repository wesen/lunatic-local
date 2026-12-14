#!/bin/bash
# Add read-only worker observers inside the disposable vLLM container.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
src=/usr/local/lib/python3.14/dist-packages/vllm/v1/worker/gpu/sample
id=$1
[[ "$id" =~ ^[a-z0-9-]+$ ]]
work=$here/.external/$id
mkdir -p "$work"
date -u
for fn in sampler.py prompt_logprob.py;do
    docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
        --entrypoint cat "$image" "$src/$fn" >"$work/orig-$fn"
    mkdir -p "$work/source"
    cp "$work/orig-$fn" "$work/source/$fn"
    python3 "$here/06-instrument.py" "$work/source/$fn" "$work/$fn"
done
bash "$here/03-serve.sh" "$id" check
python3 - "$here" "$id" "$src" <<'PY'
from pathlib import Path
import sys
here=Path(sys.argv[1])
launch=here/("replay-"+sys.argv[2]+".sh")
source=sys.argv[3]
s=launch.read_text()
c=(here/"03-client.py").read_text().split("# Executed after")[0]+(here/"06-client.py").read_text()
compile(c,"06-joined.py","exec")
(here/"06-joined.py").write_text(c)
assert s.count("03-client.py")==2
s=s.replace("03-client.py","06-joined.py")
mounts='''work="$here/.external/$run"
for f in prompt_logprob.py sampler.py;do
    mounts+=(--mount "type=bind,src=$work/$f,dst='''+source+'''/$f,readonly")
done
'''
assert s.count("server=$(docker run")==1
s=s.replace("server=$(docker run",mounts+"server=$(docker run")
s+='''
for tag in prefill last;do
    test ! -e "$work/$tag.bin"
    docker exec "$server" cat "/tmp/gb49-$tag.bin" > "$work/$tag.bin"
    sha256sum "$work/$tag.bin"
done
'''
launch.write_text(s)
PY
bash -n "$here/replay-$id.sh"
sha256sum "$here/replay-$id.sh" "$here/06-joined.py" "$here/06-instrument.py"
if test "${2:-run}" != check;then bash "$here/replay-$id.sh" "$id";fi
date -u
