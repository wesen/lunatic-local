#!/usr/bin/env python3
"""Locate the data-only model linked from the exact published source revision."""
from pathlib import Path
import json
import subprocess

here=Path(__file__).resolve().parent
revision="c64a4600f9603ab41c2455845907d754b33c495b"
repo="neroued/Qwen4-35B-A3B-NInfer"
card="model-cards/Qwen4-35B-A3B-NInfer"
api="https://huggingface.co/api/models/"+repo

def git(*args):
    return subprocess.check_output(["git","-C","../ninfer",*args],text=True)

def fetch(path):
    return json.loads(subprocess.check_output(["curl","-qfsSL","--retry","3",api+path]))

if __name__=="__main__":
    print(git("log","-1","--format=%H %cs %s",revision))
    print(git("ls-tree",revision,"third_party/"))
    manifest=json.loads(git("show",revision+":"+card+"/artifact-manifest.json"))
    file=manifest["artifact"]
    print("PIN",json.dumps(file,sort_keys=True))
    for rev in fetch("/commits/main"):
        sha=rev["id"]
        data=fetch("/revision/"+sha+"?blobs=true")
        assert data["sha"]==sha and data["id"]==repo and not data["gated"]
        f=next((t for t in data["siblings"] if t["rfilename"]==file["filename"]),None)
        if f is None:
            print("NOFILE",rev["date"],sha)
            continue
        print("MODEL",rev["date"],sha,f["size"],f["lfs"]["sha256"])
        if f["lfs"]["sha256"]==file["sha256"]:
            assert file["bytes"]==f["size"]
            meta=dict(id=repo,sha=sha,gated=False,siblings=[f])
            (here/"sources").mkdir(exist_ok=True)
            (here/"sources/ninfer.json").write_text(json.dumps(meta,sort_keys=True,indent=2)+"\n")
            print("MATCH",sha)
            break
    else:
        raise RuntimeError("No published artifact found")
