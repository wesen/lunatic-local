"""CPU/CUDA probes for the independent evaluation path. Read only model metadata and small samples."""
from safetensors import safe_open
import sys,json,torch
torch.set_num_threads(1)
dev=sys.argv[1]
torch.set_float32_matmul_precision("highest")
print("MATH",dev,torch.__version__,torch.get_float32_matmul_precision())
if dev=="cuda":
    print("CUDA",torch.cuda.get_device_name(0),torch.cuda.get_device_capability(0),torch.cuda.mem_get_info())
x=torch.tensor([0.,1.,-1.,3.,4.,6.,448.],device=dev)
assert torch.equal(x.to(torch.float8_e4m3fn).float(),x)
assert torch.equal(torch.exp2(x[:3]),torch.tensor([1.,2.,.5],device=dev))
assert (x[:,None]@x[None,:])[3,4].item()==12
assert torch.argsort(torch.tensor([.1,.9,.9],device=dev),descending=True,stable=True).tolist()==[1,2,0]
assert torch.bincount(torch.tensor([1,1,2],device=dev),minlength=4).tolist()==[0,2,1,0]
assert torch.nn.functional.pad(x,(1,0))[1:].equal(x)
assert torch.bucketize(x[1:2],x[3:]).tolist()==[0]
assert torch.where(x<0,0,x).min().item()==0
assert torch.equal(x.bfloat16().float(),x)
print("PASS stable ranking, dtype, matrix product, padding, bucket and reductions")
with open("/fixed.json") as f: rows=json.load(f)
print("FIXED",[(k,len(d["prompt"]),len(d["external"]),len(d["native"])) for k,d in rows.items()])
path="/model/model-00001-of-00001.safetensors"
with safe_open(path,framework="pt",device="cpu") as reader:
    print("COUNT",len(reader.keys()))
    for i in range(24):
        p=f"model.llm.layers.{i}."
        kinds=[(reader.get_slice(p+"mlp.experts."+w).get_dtype(),reader.get_slice(p+"mlp.experts."+w).get_shape()) for w in ("w13_weight","w13_weight_scale","w2_weight","w2_weight_scale")]
        print("EXPERT",i,kinds)
        if i==6:
            for k in sorted(reader.keys()):
                if k.startswith(p+"controllers."):print("CONTROL",k,reader.get_slice(k).get_shape())
        if i in (0,19,20,23):
            for k in ("w13_weight","w13_weight_scale","w2_weight","w2_weight_scale","w13_weight_amax","w13_weight_outer_scale_denominator"):
                key=p+"mlp.experts."+k
                if key not in reader.keys():continue
                w=reader.get_tensor(key).view(-1)[:4].to(dev)
                print("SAMPLE",i,k,w.dtype,w.float().tolist())
print("PASS scoped reads")
