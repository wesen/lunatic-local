#!/usr/bin/env python3
"""Eager, untimed Inkling-2-Mini checkpoint arithmetic on the six GB10-045 prefixes.

Only the text-only fixed loop, original single-shard tensor layout and these short histories.
One algebraic path. Precision switches round intermediate values to isolate numerical effects.
No engine imports, attention cache, speculative model, precompiled kernels or tokenizer.
"""
from pathlib import Path
import sys,math,json,hashlib,time
from safetensors import safe_open
import torch
import torch.nn.functional as F

torch.set_num_threads(1)
torch.set_float32_matmul_precision("highest")
device="cuda"
meta=json.loads(Path("/model/config.json").read_text())
c=meta["text_config"]
assert meta["model_type"]=="inkling2_loop" and c["attn_res_normalize_values"]
assert (c["hidden_size"],c["intermediate_size"],c["num_hidden_layers"])==(2304,1152,24)
assert (c["head_dim"],c["num_attention_heads"],c["num_key_value_heads"],c["d_rel"])==(128,24,8,16)
assert c["loop_config"]==dict(core_end=18,core_start=6,gate_rank=64,is_varloop=False,num_passes=3)
assert c["sconv_kernel_size"]==4 and c["n_layers_per_attn_res_block"]==6
assert c["n_routed_experts"]==128 and c["num_experts_per_tok"]==8
assert c["use_value_norm_no_gamma"] and c["use_gate_bias"] and c["unpadded_vocab_size"]==200058
V=c["unpadded_vocab_size"]
fixed=json.loads(Path("/fixed.json").read_text())
pairs=[(h,name) for h in ("external","native") for name in fixed]
eps=c["rms_norm_eps"]
assert eps==1e-6
# Every entry maps a byte to consecutive low-then-high nibble values.
levels=(0.,.5,1.,1.5,2.,3.,4.,6.)
values=levels+tuple(-x for x in levels)
lut=torch.tensor([(values[x&15],values[x>>4]) for x in range(256)],device=device)
magnitudes=torch.tensor(levels,device=device)
cuts=(magnitudes[1:]+magnitudes[:-1])/2

def fp4(x):
    # Round ties toward a code with even low bit, including the 2.5 and 5.0 boundaries.
    v=x.abs()
    i=torch.bucketize(v.contiguous(),cuts)
    i=i+((i%2==1)&(v==cuts[i.clip(max=6)])&(i<7)).long()
    return x.sign()*magnitudes[i]

def fp8(x):
    return x.clamp(-448,448).to(torch.float8_e4m3fn).float()

def activation(x,nv):
    if not use_aq:return x
    if not nv:
        v=x.reshape(-1,32)
        a=v.abs().amax(1,keepdim=True)
        scale=torch.exp2(torch.ceil(torch.log2(a/448)).clamp(min=-127))
        return (fp8(v/scale)*scale).view_as(x)
    v=x.reshape(x.shape[0],-1,16)
    outer=v.abs().amax((1,2),keepdim=True)/1536
    mx=v.abs().amax(2,keepdim=True)
    def option(div):
        s=fp8(mx/outer.masked_fill(outer==0,1)/div)*outer
        y=fp4(v/s.masked_fill(s==0,1))*s
        return y,(v-y).abs().sum(2,keepdim=True)
    a,ea=option(6)
    b,eb=option(4)
    return torch.where(eb<ea,b,a).view_as(x)

def decode_weight(w,s,amax=None,denom=None):
    if w.dtype==torch.uint8:
        assert s.dtype==torch.float8_e4m3fn and s.size(-1)*8==w.size(-1)
        v=lut[w.int()].reshape(*s.shape,16)
        v.mul_(s.float()[...,None])
        v.mul_((amax/denom)[:,None,None,None])
    else:
        assert w.dtype==torch.float8_e4m3fn and s.dtype==torch.uint8 and s.size(-1)*32==w.size(-1)
        v=w.float().reshape(*s.shape,32)
        v.mul_(torch.exp2(s.float()-127)[...,None])
    return v.flatten(-2)

def check():
    assert fp4(cuts).tolist()==[0.,1.,1.,2.,2.,4.,4.]
    assert fp4(-cuts).tolist()==[0.,-1.,-1.,-2.,-2.,-4.,-4.]
    u=torch.tensor([[[0x21,0x8f,0x77,0,0,0,0,0]]],dtype=torch.uint8,device=device)
    z=torch.ones(1,1,1,device=device)
    deq=decode_weight(u,(z*2).to(torch.float8_e4m3fn),z.view(1)*3,z.view(1)*6)
    assert deq[0,0,:6].tolist()==[.5,1.,-6.,0.,6.,6.]
    mx=decode_weight(z.expand(1,1,32).to(torch.float8_e4m3fn),(z*126).byte())
    assert mx.eq(.5).all()
    a=torch.tensor([0.,1.,-1.,6.],device=device).view(4,1).repeat(1,32)
    for nv in (True,False):assert (activation(a,nv)==a).all()
    print("PASS independent sign, nibble order, ties, block scale, zero and exactly representable rows")

def rnd(x):return x.bfloat16().float() if use_bf else x

def unit(x):
    return x*torch.rsqrt(x.square().mean(-1,keepdim=True)+eps)

def clip(x,t):
    return x*(t/(x.square().sum(-1,keepdim=True).sqrt()+1e-6)).clamp(max=1.)

def conv(x,w,dyn=None):
    # A complete sequence is available. Independent batch rows have zero left padding.
    padded=F.pad(x,(0,0,3,0))
    if dyn is None:
        taps=w[:,0].T.flip(0)
    else:
        taps=w
        dyn=dyn.view(*x.shape[:2],8,4)
    y=0.
    for lag in range(4):
        weight=taps[lag]
        if dyn is not None:weight=weight+dyn[...,lag].repeat_interleave(128,-1)
        y=y+padded[:,3-lag:3-lag+x.shape[1]]*weight
    return rnd((y+x)/math.sqrt(9 if dyn is not None else 5))

def mix(xs,q):
    st=unit(torch.stack(xs,dim=-2))
    coeff=(st@(q.reshape(-1,2304).T/math.sqrt(2304))).softmax(-2)
    return (coeff.transpose(-1,-2)@st).movedim(2,0)

def tensor(key):
    return reader.get_tensor("model.llm."+key)

def val(key):return tensor(key).to(device).float()

def layer(i,phase,partial,blocks,bank,delta):
    pref=f"layers.{i}."
    def w(k):return val(pref+k)
    def mat(x,k):return rnd(x@w("attn."+k+".weight").T)
    def norm(x,key):return rnd(unit(x)*w(key+".weight"))
    local=i in c["local_layer_ids"]
    streams=("attn","k","v","mlp")
    if bank is not None:
        base=2*(i-6)
        q=val("middle_cycle_cross_pass_queries")[base:base+2]
        kv=val("middle_cycle_cross_pass_kv_queries")[base:base+2]
        messages=mix(bank,torch.stack([q[0],kv[0],kv[1],q[1]]))
    def blend(x,j):
        if bank is None:return x
        src=messages[j]
        p="controllers."+streams[j]+"."
        h=rnd(rnd(torch.cat([unit(x),unit(src)],-1))@w(p+"down_weight").T)
        gain=torch.tanh(h@w(p+"gain_weight").T)
        forget=torch.tanh(h@w(p+"forget_weight").T)
        return (1-forget)*x+gain*src
    if i==0:inp=partial[None]
    else:inp=mix(blocks+[partial],val(f"attn_res.attn_queries.{i-1}"))
    xq,xk,xv=[norm(blend(inp[0 if local else j],j),"attn_norm" if local else t+"_input_norm")
              for j,t in enumerate("qkv")]
    b,t=xq.shape[:2]
    q=mat(xq,"wq_du").view(b,t,24,128)*w("attn.q_l2_clip.scale")
    r=mat(xq,"wr_du").view(b,t,24,16)*w("attn.rel_l2_clip.scale")
    # All observed positions are below the floor of global log scaling.
    assert t<=min(c["log_scaling_n_floor"],c["rel_extent"],c["sliding_window_size"])
    q=rnd(clip(q,c["qk_l2_clip_threshold"])).transpose(1,2)
    r=rnd(clip(r,c["rel_l2_clip_threshold"])).transpose(1,2)
    def read(x,letter):
        y=mat(x,"w"+letter+"_dv")
        p=f"attn.{letter}_sconv."
        if local:z=conv(y,w(p+"weight"))
        else:z=conv(y,w(p+"static_w"),rnd(x@w(p+"weight_proj").T))
        z=z.view(b,t,8,128)
        z=rnd(clip(z,c["qk_l2_clip_threshold"]) if letter=="k" else unit(z))
        return z.transpose(1,2).repeat_interleave(3,1)
    k,v=read(xk,"k"),read(xv,"v")
    rel=(r@w("attn.rel_logits_proj.proj")[:,:t]).gather(-1,delta.clamp(min=0).expand(b,24,t,t))
    sinks=mat(xq,"attn_sink_proj").transpose(1,2).unsqueeze(-1)
    logits=(q@k.transpose(-1,-2))/math.sqrt(128)+rnd(rel)
    logits=logits.masked_fill(delta<0,-torch.inf)
    probs=torch.cat([logits,sinks],-1).softmax(-1)[...,:t]
    y=(probs@v).transpose(1,2).reshape(b,t,-1)*mat(xq,"gate_attn").sigmoid()
    att=conv(mat(rnd(y),"wo_ud"),w("attn_sconv.weight"))
    first=(i%6==0)
    if first:blocks.append(partial)
    cur=att if first else partial+att
    x=norm(blend(mix(blocks+[cur],val(f"attn_res.mlp_queries.{i}"))[0],3),"mlp_norm").view(-1,2304)
    router=(x@w("mlp.gate.weight").T).sigmoid()
    ids=(router+w("mlp.gate.bias")).argsort(dim=-1,descending=True,stable=True)[:,:8]
    g=router.gather(1,ids)
    g=c["route_scale"]*g/(g.sum(1,keepdim=True)+1e-20)
    moe=experts(pref,x,ids,g,i<20).view(b,t,-1)
    out=rnd(cur+conv(moe,w("mlp_sconv.weight")))
    return out,ids.reshape(b,t,8),x.view(b,t,-1),att,moe

def experts(prefix,x,ids,g,nv):
    # Sort the 8 assignments per token, apply the weight of each expert only to its rows,
    # restore token order, then sum deterministically. Decode one expert group at a time.
    inds=ids.flatten()
    order=inds.argsort(stable=True)
    counts=torch.bincount(inds,minlength=128).tolist()
    x=activation(x,nv)
    g=g.flatten()[order].view(-1,1)
    x=x[order//8]
    layers=[]
    for tag in ("w13","w2"):
        p=prefix+"mlp.experts."+tag+"_weight"
        data=[tensor(p),tensor(p+"_scale")]
        if nv:data.extend([tensor(p+"_amax"),tensor(p+"_outer_scale_denominator")])
        layers.append(data)
    def group(weights,low,hi):
        args=[(w[low:hi] if i<3 else w).to(device) for i,w in enumerate(weights)]
        return decode_weight(*args)
    a=0
    outputs=[]
    # Eight 2304x2304 matrices occupy 162 MiB after expansion. Avoid a full-model FP32 copy.
    chunk=8
    for start in range(0,128,chunk):
        stop=start+chunk
        n=sum(counts[start:stop])
        if not n:continue
        pieces=counts[start:stop]
        def project(src,index):
            weight=group(layers[index],start,stop)
            return rnd(torch.cat([part@w.T for part,w in zip(src.split(pieces),weight) if part.shape[0]]))
        u=project(x[a:a+n],0)
        gate,up=u[:,0::2],u[:,1::2]
        cap,lin=c["mlp_gate_softcap"],c["mlp_up_softcap"]
        mid=rnd(cap*torch.tanh(gate/cap)*gate.sigmoid()*lin*torch.tanh(up/lin)*g[a:a+n])
        outputs.append(project(activation(mid,nv),1))
        a+=n
    assert a==len(inds)
    return rnd(torch.cat(outputs)[order.argsort()].view(-1,8,2304).sum(1))

def schedule():
    yield from ((i,0) for i in range(6))
    for phase in range(3):
        yield from ((i,phase) for i in range(6,18))
    yield from ((i,0) for i in range(18,24))

def summary(x):
    return [round(v,7) for v in [x.mean().item(),x.square().mean().sqrt().item(),x.abs().amax().item()]]

@torch.inference_mode()
def evaluate(profile,short):
    global use_bf,use_aq
    use_bf=profile in ("bf","both")
    use_aq=profile in ("aq","both")
    assert profile in ("fp32","bf","aq","both")
    print("PROFILE",profile,"round_bf16",use_bf,"round_expert_inputs",use_aq,"short",short)
    check()
    # On each of six fixed histories, evaluate the full causal sequence in one pass.
    # For label j, the logit row is len(prompt)+j-1. Omit the last input label.
    batch=pairs[:3] if short else pairs
    def length(k):return fixed[k]["wrong"][0]+1 if short else len(fixed[k]["native"])
    seqs=[fixed[k]["prompt"]+fixed[k][h][:length(k)-1] for h,k in batch]
    t=max(map(len,seqs))
    ids=torch.tensor([s+[0]*(t-len(s)) for s in seqs])
    delta=torch.arange(t,device=device)
    delta=delta[:,None]-delta[None,:]
    partial=rnd(unit(tensor("embed.weight")[ids].to(device).float())*val("embed_norm.weight"))
    blocks=[]
    bank=None
    prelude=None
    points=[len(fixed[k]["prompt"])-1+fixed[k]["wrong"][0] for h,k in batch]
    for visit,(i,phase) in enumerate(schedule()):
        if i==6 and phase==0:prelude=(partial,blocks.copy())
        elif i==6:
            bank=blocks[len(prelude[1])+1:]+[partial]
            assert len(bank)==2
            partial,blocks=prelude[0],prelude[1].copy()
        if i==18:bank=None
        partial,route,mlp,att,moe=layer(i,phase,partial,blocks,bank,delta)
        if not partial.isfinite().all():raise ValueError(("nonfinite",visit))
        print("LAYER",profile,visit,i,phase,len(blocks),summary(partial))
        for row,j in enumerate(points[:3]):
            print("AT",profile,visit,batch[row][1],j,route[row,j].tolist(),summary(mlp[row,j]),
                  summary(att[row,j]),summary(moe[row,j]),summary(partial[row,j]),partial[row,j,:8].tolist())
    assert visit==47 and len(blocks)==4
    x=rnd(unit(mix(blocks+[partial],val("attn_res.output_query"))[0])*val("norm.weight"))
    head=tensor("unembed.weight")[:V].to(device).float()
    for row,(h,k) in enumerate(batch):
        p=len(fixed[k]["prompt"])-1
        stop=p+length(k)
        cap=c["final_logit_softcapping"]
        logits=cap*torch.tanh((x[row,p:stop]@head.T)/cap)
        assert logits.isfinite().all()
        scores=logits.log_softmax(-1)
        best,idx=scores.topk(2,dim=-1)
        q=fixed[k]
        labels=torch.tensor([q[h][:length(k)],q["prior" if h=="external" else "native"][:length(k)]],device=device).T
        lp=scores.gather(1,labels)
        ranks=(scores>lp[:,0:1]).sum(-1)+1
        for j,(target,values,pred,leading,r) in enumerate(zip(labels.tolist(),lp.tolist(),idx.tolist(),best.tolist(),ranks.tolist())):
            print("OUT",profile,h,k,j,*target,*pred,*values,*leading,r)
    print("DONE",profile,"peak_bytes",torch.cuda.max_memory_allocated(),"time",time.time())

if __name__=="__main__":
    print("CONFIG",meta["model_type"],torch.get_float32_matmul_precision())
    short=sys.argv[1]=="short"
    assert short or sys.argv[1]=="all"
    print("INPUT",hashlib.sha256(Path("/fixed.json").read_bytes()).hexdigest(),time.time())
    with safe_open("/model/model-00001-of-00001.safetensors",framework="pt",device="cpu") as reader:
        for profile in sys.argv[2:]:evaluate(profile,short)
