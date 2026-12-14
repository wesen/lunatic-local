#!/usr/bin/env python3
"""Check the shared math program in local CPU PyTorch, using small synthetic examples."""
from pathlib import Path
import json, sys
import torch
here=Path(__file__).resolve().parent
code=(here/"02-math.py").read_text()
def replace(a,b):
    global code
    assert code.count(a)==1
    code=code.replace(a,b)
replace('device="cuda"','device="cpu"')
replace('meta=json.loads(Path("/model/config.json").read_text())','meta=source')
replace('fixed=json.loads(Path("/fixed.json").read_text())','fixed=archive')
rows=(here/"00-source.txt").read_text().splitlines()
model=json.loads(next(s[7:] for s in rows if s.startswith("CONFIG ")))
archive=json.loads(next(here.parents[1].glob("GB10-045--*/scripts/00-fixed.json")).read_text())
d=dict(source=model,archive=archive,__name__="test")
exec(compile(code,"02-math.py","exec"),d)
d["use_aq"]=True
d["use_bf"]=False
d["check"]()
assert len(list(d["schedule"]()))==48
assert list(d["schedule"]())[18]==(6,1)
assert list(d["schedule"]())[42]==(18,0)
x=torch.arange(4.).view(1,4,1)
a=d["conv"](x,torch.tensor([[[1.,2.,3.,4.]]]))
assert torch.equal(a[0,:,0]*5**.5,torch.tensor([0.,5.,13.,23.])) or torch.allclose(
    a[0,:,0]*5**.5,torch.tensor([0.,5.,13.,23.]),rtol=4*torch.finfo(torch.float32).eps,atol=0)
b=d["conv"](x.expand(1,4,1024),torch.tensor([[4.],[3.],[2.],[1.]]).expand(4,1024),
            torch.zeros(1,4,8,4))
assert torch.allclose(b[0,:,0]*3,torch.tensor([0.,5.,13.,23.]),rtol=4*torch.finfo(torch.float32).eps,atol=0)
print("PASS sequence, static oldest and dynamic newest tap at four positions")
# The same signal in all input channels has an easily checked direction after normalization.
a=torch.ones(1,1,2304)
m=d["mix"]([a,-a],torch.zeros(4,2304))
assert not m.abs().any() and m.shape==(4,1,1,2304)
# Simulate tensor layout on a few rows without allocating a full model. Execute both per-expert
# matrix products with the real tensor shapes for the first eight experts in one layer.
class Weights:
    def __init__(self,nv):self.nv=nv
    def get_tensor(self,key):
        if ".mlp.experts." in key:
            k=2304 if ".w13_" in key else 1152
            if key.endswith("_scale"):
                w=torch.tensor(1.0,dtype=torch.float8_e4m3fn) if self.nv else torch.tensor(116,dtype=torch.uint8)
                return w.expand(128,2304,k//(16 if self.nv else 32))
            if key.endswith("_amax"):return torch.ones(128)
            if key.endswith("_denominator"):return torch.tensor([2688.])
            v=torch.tensor(0x21,dtype=torch.uint8) if self.nv else torch.tensor(1.,dtype=torch.float8_e4m3fn)
            return v.expand(128,2304,k//(2 if self.nv else 1))
        raise ValueError(key)
for nv in (True,False):
    d["reader"]=Weights(nv)
    ids=torch.arange(8)[None,:].expand(2,8)
    out=d["experts"]("layers.0.",torch.cat([torch.ones(1,2304),torch.zeros(1,2304)]),ids,torch.ones(2,8),nv)
    print("OUTPUT",out.shape,out[0,:2],out[1,:2],out[0].min(),out[0].max(),out.isfinite().all())
    assert out.shape==(2,2304) and out[0].min()>0 and out[1].abs().max()==0 and (out[0]==out[0,0]).all()
    print("PASS routed projection",nv,float(out[0,0]))
print("PASS",torch.__version__)

# Execute representative layer types through the real indexing and controller paths.
import re
sizes={}
for line in rows:
    if line.startswith("TENSOR "):
        _,name,ty,shape=line.split(" ",3)
        sizes[name]=json.loads(shape)
class Shapes(Weights):
    def get_tensor(self,key):
        if ".mlp.experts." in key:return super().get_tensor(key)
        if ".controllers." in key:
            shape=(64,4608) if key.endswith(".down_weight") else (2304,64)
        elif ".layers." in key:
            i=int(key.split(".")[3])
            shape=sizes[key.replace(f".layers.{i}.",".layers.0." if i%6!=5 else ".layers.23.")]
        else:shape=sizes[key]
        if ".gate.bias" in key:return torch.arange(128).float()*-.01
        return torch.tensor(1. if "norm" in key or "clip" in key else .0001).expand(*shape)

d["use_bf"]=True
a=torch.ones(1,4,2304)
delta=torch.arange(4)[:,None]-torch.arange(4)[None,:]
for i,phase in [(0,0),(5,0),(6,1),(11,2),(23,0)]:
    d["reader"]=Shapes(i<20)
    result=d["layer"](i,phase,a,[] if i==0 else [a],[a,a] if phase else None,delta)
    assert result[0].shape==a.shape and result[0].isfinite().all()
    assert result[1][0,0].tolist()==list(range(8))
    print("PASS synthetic layer",i,phase,d["summary"](result[0]))
