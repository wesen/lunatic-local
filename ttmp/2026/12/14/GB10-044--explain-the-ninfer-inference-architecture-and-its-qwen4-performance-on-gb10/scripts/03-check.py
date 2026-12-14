#!/usr/bin/env python3
"""Check the pinned checkout, line ranges and (when present) all repository blob links."""
from pathlib import Path
import hashlib, json, re, sys
d=Path(__file__).resolve().parent
sources=json.loads((d/"03-sources.json").read_text())
ref="c64a4600f9603ab41c2455845907d754b33c495b"
perf="218171ca023945861d64f5e4373499ab6d96a06e"
def verify(rev,file,start,end):
    if rev==perf:
        assert file=="docs/performance/qwen4-35b-a3b.md"
        file="measurements.md"
    else:
        assert rev==ref
    if file.endswith(".md"):file+=".src"
    data=(d/".source"/file).read_bytes()
    assert 1<=start<=end<=len(data.splitlines()),(file,start,end)
    return hashlib.sha256(data).hexdigest()
for label,(file,start,end) in sources.items():
    print(label,verify(ref,file,start,end),file,start,end)
print("PASS",len(sources),"references across",len({f for f,*_ in sources.values()}),"files")
if len(sys.argv)>1:
    note=Path(sys.argv[1]).read_text()
    base="https://github.com/Neroued/ninfer/blob/"
    links=re.findall(re.escape(base)+r"([0-9a-f]+)/([^#\s)]+)#L(\d+)-L(\d+)",note)
    assert note.count(base)==len(links) and links
    for rev,file,a,b in links:
        verify(rev,file,int(a),int(b))
    print("PASS",len(links),"article anchors checked against local revisions")
