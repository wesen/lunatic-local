"""Add only the bling provider to Pi, preserving existing providers and defaults."""
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

path = Path(sys.argv[1])
models = [
    ("q4", "Qwen4 35B-A3B NVFP4 + DFlash2", 18672),
    ("Inkling-2-Mini", "Inkling 2 Mini + Inco", 18673),
    ("Qwen3.5-4B", "Qwen3.5 4B Q4_K_M", 18674),
    ("Qwen3.6-35B-A3B", "Qwen3.6 35B-A3B UD-IQ4_XS", 18675),
    ("Flint-v1.1-NVFP4", "Flint v1.1 NVFP4", 18676),
]
base = "http://192.168.0.93"
provider = {
    "baseUrl": f"{base}:18672/v1",
    "api": "openai-completions",
    "apiKey": "local",
    "compat": {"maxTokensField": "max_tokens", "supportsStore": False},
    "models": [
        dict(id=ident, name=label+" (bling)", baseUrl=f"{base}:{port}/v1",
             contextWindow=32768, maxTokens=8192, input=["text"],
             cost=dict(input=0, output=0, cacheRead=0, cacheWrite=0))
        for ident, label, port in models
    ],
}
raw = path.read_text()
existing = json.loads(raw)
assert not path.is_symlink() and "bling" not in existing["providers"]
start = re.search(r'"providers"\s*:\s*\{',raw).end()
entry = json.dumps({"bling": provider}, indent=2)[2:-2]
entry = "\n".join("  "+line for line in entry.splitlines())
updated = raw[:start] + "\n" + entry + ("," if existing["providers"] else "") + raw[start:]
existing["providers"]["bling"] = provider
assert json.loads(updated) == existing
with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
    out.write(updated)
assert path.read_text() == raw
Path(out.name).replace(path)
print("Added bling models", [row[0] for row in models])
