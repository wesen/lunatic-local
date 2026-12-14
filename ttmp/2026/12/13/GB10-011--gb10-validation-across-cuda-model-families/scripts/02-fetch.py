#!/usr/bin/env python3
"""Retrieve data-only model files from a pinned HF revision. No imports from the model.
Run in the Spark workspace parent. Use --list for the offline inventory.
"""
from pathlib import Path
from datetime import datetime,timezone
import sys, hashlib, json, time, shutil, subprocess
from urllib.parse import quote

here=Path(__file__).resolve().parent
wanted={
    "dense":["Qwen3.5-4B-Q4_K_M.gguf"],
    "moe":["Qwen3.6-35B-A3B-UD-IQ4_XS.gguf"],
    "flint":["Flint-v1.1-NVFP4.gguf"],
    "draft":["config.json","model.safetensors"],
    "q4":["config.json","generation_config.json","hf_quant_config.json","model.safetensors.index.json","tokenizer_config.json","tokenizer-compat/tokenizer_config.json","tokenizer-compat/tokenizer.json","tiktoken.model"]+[f"model-{i:05d}-of-00011.safetensors" for i in range(1,12)]
}


def digest(path,info):
    b=path.stat().st_size
    if "lfs" in info:
        h=hashlib.sha256()
        want=info["lfs"]["sha256"]
    else:
        h=hashlib.sha1(f"blob {b}\0".encode())
        want=info["blobId"]
    with path.open("rb") as f:
        while chunk:=f.read(8*1024*1024):
            h.update(chunk)
    if b!=info["size"] or h.hexdigest()!=want:
        raise ValueError(f"unexpected digest or byte count for {path}: {b} {h.hexdigest()}")
    return h.hexdigest()


def fetch(key,listing):
    meta=json.loads((here/"sources"/(key+".json")).read_text())
    assert meta["gated"]==False and len(meta["sha"])==40
    files={f['rfilename']:f for f in meta["siblings"]}
    total=sum(files[name]["size"] for name in wanted[key])
    print(datetime.now(timezone.utc).isoformat(),key,meta["id"],meta["sha"],total)
    if listing:
        return
    root=Path.cwd()/"weights"/key
    root.mkdir(exist_ok=True,parents=True)
    assert (Path.cwd()/"slim/.probe-root").is_file()
    for name in wanted[key]:
        f=files[name]
        dst=root/name
        dst.parent.mkdir(exist_ok=True,parents=True)
        url="https://huggingface.co/"+meta["id"]+"/resolve/"+meta["sha"]+"/"+quote(name,safe="/")
        print("FETCH",name,f["size"])
        if dst.is_file():
            print("EXISTS",digest(dst,f))
            continue
        part=dst.with_suffix(dst.suffix+".part")
        start=time.monotonic()
        if shutil.disk_usage(root).free < f["size"]:
            raise RuntimeError("insufficient free bytes for "+name)
        if not part.exists() or part.stat().st_size<f["size"]:
            subprocess.run(["curl","-qfsSL","--continue-at","-","--retry","3","--retry-delay","3","--output",str(part),url],check=True)
        actual=digest(part,f)
        part.rename(dst)
        print("OK",actual,"seconds",round(time.monotonic()-start,3))
    print("COMPLETE",key,datetime.now(timezone.utc).isoformat())


if __name__=="__main__":
    args=sys.argv[1:]
    for key in (list(wanted) if args==["--list"] else args):
        fetch(key,args==["--list"])
