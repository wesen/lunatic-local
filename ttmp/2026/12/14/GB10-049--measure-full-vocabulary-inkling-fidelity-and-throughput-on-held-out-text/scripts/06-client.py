# Append this to the GB10-045 client instead of its CLI entry point.
from pathlib import Path
import hashlib
assert mode=="ordinary" and list(rows)==["prose","code","tool"]
assert hashlib.sha256(Path(__file__).with_name("00-ids.json").read_bytes()).hexdigest()=="7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9"
query(rows["tool"][:2],1,prompt_logprobs=20)
for tag in ("prefill","last"):
    flag=Path("/tmp/gb49-"+tag)
    flag.touch(exist_ok=False)
    try:
        for name,ids in rows.items():
            if tag=="prefill":
                lp=query(ids,1,prompt_logprobs=20)["prompt_logprobs"]
                for j in range(256,512):
                    emit("VF",name,j,ids[j],{int(k):v["logprob"] for k,v in lp[j].items()})
            else:
                for j in range(256,512):
                    c=query(ids[:j],1,logprobs=2,return_tokens_as_token_ids=True)
                    emit("LAST",name,j,ids[j],c["token_ids"][0],top(c)[0])
    finally:
        flag.unlink()
    print("RECORDED",tag,Path(str(flag)+".bin").stat().st_size,flush=True)
