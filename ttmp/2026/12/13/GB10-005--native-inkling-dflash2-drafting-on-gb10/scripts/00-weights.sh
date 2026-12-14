#!/bin/bash
# Run on GB10 in the parent directory of repo. No remote model Python is executed.
set -euo pipefail
date -u
mkdir -p df2
cd df2
base=https://huggingface.co/incoai/Inkling-2-Mini-DFlash2
rev=4f9088ea66c21f2b99ed657d1941c306b03e84d2
echo "$base $rev"
curl --retry 3 -fsSL "$base/raw/$rev/config.json" -o config.json
if ! test -f model.safetensors; then
    curl --retry 3 -fsSL "$base/resolve/$rev/model.safetensors" -o model.download
    echo '217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee  model.download' | sha256sum --check
    mv model.download model.safetensors
fi
echo '217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee  model.safetensors' | sha256sum --check
wc -c config.json model.safetensors
sha256sum config.json model.safetensors
cat config.json
python3 - <<'PY'
import json, struct
with open("model.safetensors","rb") as f:
    length=struct.unpack("<Q",f.read(8))[0]
    header=json.loads(f.read(length))
    print("header_length",length)
    for name, desc in sorted(header.items()):
        print(name,desc)
PY
date -u
