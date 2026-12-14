#!/bin/bash
# Run from the Spark workspace parent. Check only public model and runtime inputs.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
src="$here/sources"
mkdir -p "$src"
archive=sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
arm=sha256:ecdf0ccc663d86332459f5a50a38c30861a5079bc3924aa08fdc657ef10dd648
docker manifest inspect "vllm/vllm-openai@$archive" > "$src/image.json"
python3 - "$src/image.json" "$arm" <<'PY'
import json,sys
index=json.load(open(sys.argv[1]))
[digest]=[r["digest"] for r in index["manifests"] if r["platform"]["architecture"]=="arm64"]
print("arm64 manifest",digest)
assert digest==sys.argv[2]
PY
image=vllm/vllm-openai:inkling-2-mini
docker image inspect "$image" --format '{{.Architecture}} {{.Id}}'
test "$(docker image inspect "$image" --format '{{.Id}}')" = "$archive"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --entrypoint python3 "$image" -c 'import importlib.metadata as m; print({k:m.version(k) for k in ("vllm","torch","triton")})'
url='https://huggingface.co/api/models/thinkingmachines/Inkling-2-Mini/revision/ed40e7da625f594fc9c4990f5f66be24873c22d7?blobs=true'
echo "$url"
curl -fsSL --retry 2 "$url" -o "$src/target.json"
python3 - "$src/target.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
root=Path("/home/manuel/data/inkling/models/Inkling-2-Mini")
upstream=json.load(open(sys.argv[1]))
assert upstream["sha"]=="ed40e7da625f594fc9c4990f5f66be24873c22d7"
files={f["rfilename"]:f for f in upstream["siblings"]}
for p in sorted(root.rglob("*")):
    rel=str(p.relative_to(root))
    if not p.is_file() or rel not in files or rel.startswith("."):continue
    record=files[rel]
    data=hashlib.sha256()
    obj=hashlib.sha1(("blob "+str(p.stat().st_size)+"\0").encode())
    with p.open("rb") as f:
        while b:=f.read(8*1024*1024):
            data.update(b)
            if "lfs" not in record:obj.update(b)
    ok=(record["lfs"]["sha256"]==data.hexdigest()) if "lfs" in record else record["blobId"]==obj.hexdigest()
    print(rel, p.stat().st_size, data.hexdigest(), "equal",ok,flush=True)
PY
sha256sum df2/{config.json,model.safetensors}
date -u
