#!/usr/bin/env python3
"""Keep GB10-046's layer equations intact, replacing only fixture construction and output."""
from pathlib import Path
import sys,hashlib,json
src=Path("/math.py").read_bytes()
assert hashlib.sha256(src).hexdigest()=="52e73a646c447d30e6c05bfdcaa99c07a2b365c05c43cb72f1ede3f5425091da"
src=src.decode()
ids=Path("00-ids.json").read_bytes()
assert hashlib.sha256(ids).hexdigest()=="7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9"
windows=json.loads(ids)
assert list(windows)==["prose","code","tool"] and all(len(x)==512 for x in windows.values())
def edit(a,b):
    global src
    assert src.count(a)==1,(a,src.count(a))
    src=src.replace(a,b)
edit('fixed=json.loads(Path("/fixed.json").read_text())',
     'fixed={k:dict(prompt=x[:256],native=x[256:],wrong=[0]) for k,x in windows.items()}')
edit('batch=pairs[:3] if short else pairs','batch=pairs[3:]')
src=src[:src.index('        scores=logits.log_softmax(-1)')]
src+='''
        assert logits.shape==(256,200058) and logits.dtype==torch.float32
        print("SAVE",profile,k,logits.shape,"first",logits[0].argmax().item(),"last",logits[-1].argmax().item())
        logits.cpu().contiguous().numpy().tofile(file)
    print("DONE",profile,time.time())
'''
exec(compile(src,"GB10-046/02-math.py","exec"),globals())
import io
import numpy as np
from tempfile import TemporaryFile
with TemporaryFile() as f:
    torch.tensor([1.,2.,3.],device="cuda",dtype=torch.float32).cpu().numpy().tofile(f)
    f.seek(0)
    assert np.fromfile(f,dtype="<f4").tolist()==[1.,2.,3.]
print("PASS GPU to CPU NumPy little-endian FP32 binary round trip")
with safe_open("/model/model-00001-of-00001.safetensors",framework="pt",device="cpu") as reader:
    for arm in sys.argv[1:]:
        name=Path("/out")/f"ref-{arm}.bin"
        with name.open("xb") as file:
            evaluate(arm,False)
        assert name.stat().st_size==768*200058*4
        with name.open("rb") as f:print("HASH",name,hashlib.file_digest(f,"sha256").hexdigest())
