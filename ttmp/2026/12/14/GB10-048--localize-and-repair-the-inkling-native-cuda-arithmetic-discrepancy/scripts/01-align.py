#!/usr/bin/env python3
"""Attach comparisons to GB10-046's existing equations. No other implementation of the model."""
from pathlib import Path
import hashlib,sys,json
import torch

def read(visit,name,dtype):
    def chunk(a,n):
        raw=bytearray((folder/f"v{visit:02}-{a:02}-{n:02}-{name}").read_bytes())
        return torch.frombuffer(raw,dtype=dtype).view(n,-1)
    z=torch.cat([chunk(0,44)]+[chunk(j,1) for j in range(44,48)]).cuda()
    return z if dtype==torch.int32 else z.float()

def snapshot(name,z):
    # The quanta on disk are little-endian BF16 except for router metadata and the down projection.
    tp={"ids":torch.int32,"g":torch.float32,"part":torch.float32}.get(name,torch.bfloat16)
    y=read(visit,name,tp).reshape_as(z)
    def by_row(x):return x.reshape(48,-1)
    if name=="ids":
        same=(z.sort(-1).values==y.sort(-1).values).all(-1)
        shared=(z[:,:,None]==y[:,None,:]).any(-1)
        print("ROUTE",label,visit,int(same[:44].sum()),int(same[44:].sum()),int(shared.sum()),z[-1].tolist(),y[-1].tolist())
    else:
        a,b=by_row(z),by_row(y)
        assert a.isfinite().all() and b.isfinite().all(),(visit,name)
        # Store sums over identical rows and final position separately. No tolerance inferred from these.
        def measure(rows):
            u,v=a[rows],b[rows]
            delta=v-u
            return [u.square().sum(),v.square().sum(),(delta*delta).sum(),delta.abs().max(),(u==v).sum(),(u*v).sum()]
        stats=torch.stack(measure(slice(0,44))+measure(slice(44,48))+measure(47)).tolist()
        print("DIFF",label,visit,name,a.shape[1],*stats)
        if name=="part":
            # Combine in native visitation order using the same BF16 rounding at the output.
            acc=0.
            for j in range(8):acc=acc+y.view(48,8,-1)[:,j]
            global moe_native
            moe_native=acc.bfloat16().float()
        if name=="moe":raise AssertionError()
    return y.to(z.dtype) if isolated else z

def moe_check(z):
    a=z.reshape(48,-1)
    b=moe_native
    d=a-b
    def measure(rows):
        u,v=a[rows],b[rows]
        return [u.square().sum(),v.square().sum(),d[rows].square().sum(),d[rows].abs().max(),(u==v).sum(),(u*v).sum()]
    print("DIFF",label,visit,"moe",a.shape[1],*torch.stack(measure(slice(0,44))+measure(slice(44,48))+measure(47)).tolist())
    return b.view_as(z) if isolated else z

src=Path("/math.py").read_text()
def change(a,b):
    global src
    assert src.count(a)==1,(a,src.count(a))
    src=src.replace(a,b)
change('batch=pairs[:3] if short else pairs','batch=[("external","math")]')
change("    global use_bf,use_aq","    global use_bf,use_aq,visit")
change('    pref=f"layers.{i}."','    partial=snapshot("input",partial)\n    pref=f"layers.{i}."')
change('    b,t=xq.shape[:2]',"""    xq=snapshot("xq",xq)
    xk=snapshot("xk",xk)
    xv=snapshot("xv",xv)
    b,t=xq.shape[:2]""")
change('    def read(x,letter):','''    q=snapshot("q",q.transpose(1,2)).transpose(1,2)
    r=snapshot("r",r.transpose(1,2)).transpose(1,2)
    def read(x,letter):''')
change('sinks=mat(xq,"attn_sink_proj").transpose','sinks=snapshot("sink",mat(xq,"attn_sink_proj")).transpose')
change('*mat(xq,"gate_attn").sigmoid()','*snapshot("gate",mat(xq,"gate_attn")).sigmoid()\n    y=snapshot("y",rnd(y))')
change('    first=(i%6==0)','    att=snapshot("att",att)\n    first=(i%6==0)')
change('    router=(x@','    x=snapshot("mlp",x)\n    router=(x@')
change('    g=router.gather(1,ids)','    ids=snapshot("ids",ids)\n    g=router.gather(1,ids)')
change('    moe=experts(pref,x,ids,g,i<20).view(b,t,-1)','''    g=snapshot("g",g)
    moe=moe_check(experts(pref,x,ids,g,i<20).view(b,t,-1))''')
change('    return out,ids.reshape','    out=snapshot("out",out)\n    return out,ids.reshape')
change('    return rnd(torch.cat(outputs)[order.argsort()].view(-1,8,2304).sum(1))','''    projected=torch.cat(outputs)[order.argsort()].view(-1,8,2304)
    snapshot("part",projected)
    return rnd(projected.sum(1))''')
# The last row is the math disagreement. Save the free and conditional results at its five positions.
src=src[:src.index('if __name__=="__main__":')]
exec(compile(src,"GB10-046/02-math.py","exec"),globals())
assert torch.frombuffer(bytearray([128,63,0,192]),dtype=torch.bfloat16).tolist()==[1.,-2.]
assert torch.frombuffer(bytearray([1,0,0,0]),dtype=torch.int32).tolist()==[1]
print("PASS little endian BF16 and I32 frombuffer")
with safe_open("/model/model-00001-of-00001.safetensors",framework="pt",device="cpu") as reader:
    for label in sys.argv[1:]:
        tag,mask,mode,style=label.split(":")
        isolated=style=="local"
        assert style in ("local","free")
        folder=Path(tag+"-"+mask)
        print("START",label)
        evaluate(mode,True)
        print("END",label)
