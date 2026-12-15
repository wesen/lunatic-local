"""Expose only distinct effort levels in the installed bling provider."""
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

path = Path(sys.argv[1])
raw = path.read_text()
data = json.loads(raw)
models = data["providers"]["bling"]["models"]
levels = {
    "q4": dict(off="none", minimal=None, low="low", medium=None, high="high", xhigh="xhigh"),
    "Inkling-2-Mini": dict(off="none", minimal="minimal", low="low", medium="medium", high="high", xhigh="xhigh"),
    "Qwen3.5-4B": dict(off="none", minimal=None, low=None, medium=None, high="high"),
    "Qwen3.6-35B-A3B": dict(off="none", minimal=None, low=None, medium=None, high="high"),
}
updated = raw
for model in models:
    if model["id"] not in levels:
        continue
    fields = dict(reasoning=True, thinkingLevelMap=levels[model["id"]], compat=dict(supportsReasoningEffort=True))
    if all(model.get(k)==v for k,v in fields.items()):
        continue
    assert not fields.keys() & model.keys()
    old = json.dumps(model, indent=2).replace("\n","\n        ")
    assert updated.count(old)==1
    model.update(fields)
    updated = updated.replace(old,json.dumps(model,indent=2).replace("\n","\n        "))
assert json.loads(updated)==data
if updated != raw:
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        out.write(updated)
    assert not path.is_symlink() and path.read_text()==raw
    Path(out.name).replace(path)
print("Thinking controls", list(levels))
