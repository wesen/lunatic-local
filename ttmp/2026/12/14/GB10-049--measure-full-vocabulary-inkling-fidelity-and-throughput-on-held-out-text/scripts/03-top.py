# Executed after the frozen GB10-045 query() implementation in the same client process.
import hashlib
assert mode=="ordinary" and list(rows)==["prose","code","tool"]
assert hashlib.sha256(Path(__file__).with_name("00-ids.json").read_bytes()).hexdigest()=="7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9"
probe=query(rows["tool"][:2],1,prompt_logprobs=20)["prompt_logprobs"][-1]
assert 20<=len(probe)<=21 and str(rows["tool"][1]) in probe
print("PASS prompt_logprobs",len(probe),flush=True)
for name,ids in rows.items():
    scores=query(ids,1,prompt_logprobs=20)["prompt_logprobs"]
    assert len(ids)==len(scores)==512
    for j in range(256,512):
        lp=scores[j]
        assert 20<=len(lp)<=21 and str(ids[j]) in lp
        emit("VF",name,j,ids[j],{int(k):v["logprob"] for k,v in lp.items()})
print("DONE 768",flush=True)
