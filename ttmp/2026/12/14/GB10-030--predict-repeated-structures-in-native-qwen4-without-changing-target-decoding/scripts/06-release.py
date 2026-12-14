#!/usr/bin/env python3
"""Verify the pre-test snapshot against committed production source, and compare release manifests."""
import gzip,hashlib,re,subprocess
from pathlib import Path
here=Path(__file__).resolve().parent
release=here/"06-release.txt"
old=here.parents[1]/"GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10"/"scripts/06-release.txt"

def manifest(p):
    return {name:sha for sha,name in re.findall(r"^([0-9a-f]{64})  (.+)$",p.read_text(),re.M)}
a,b=manifest(old),manifest(release)
assert a.keys()==b.keys()
def git(*args):return subprocess.check_output(["git",*args],cwd=here)
def digest(data):return hashlib.sha256(data).hexdigest()
path="crates/cuda/src/qwen4_runner.rs"
blob=re.search(rb"^index \w+\.\.(\w+) ",gzip.decompress((here/"04-slope.diff.gz").read_bytes()),re.M)[1].decode()
# Reconstruct the snapshot from d57cf0b solely by removing the two test definitions.
src=git("show","d57cf0b:"+path)
begin=src.index(b"#[test]\nfn qwen4_periodic_proposals_keep")
end=src.index(b"struct QsaSlotBufs",begin)
assert src[begin:end].count(b"#[test]")==2
runner=src[:begin]+src[end:]
assert digest(runner)==b[path]
assert hashlib.sha1(b"blob "+str(len(runner)).encode()+b"\0"+runner).hexdigest().startswith(blob)
print("pre-test blob",blob,"sha256",b[path],"committed",digest(src))
print("inputs",sum(not x.startswith("target/") for x in a))
for name in sorted(a):
    if a[name]!=b[name]:print("changed",name,a[name],b[name])
    if name.startswith("target/"):continue
    assert a[name]==digest(git("show","0caab80:"+name)),name
    if name!=path:assert a[name]==b[name],name
print("only production change in recorded build inputs",path)
