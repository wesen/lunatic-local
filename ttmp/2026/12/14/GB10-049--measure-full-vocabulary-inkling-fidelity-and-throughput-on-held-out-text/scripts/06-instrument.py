"""Create two read-only, ephemeral vLLM observation points on immutable upstream worker sources."""
import hashlib,sys
from pathlib import Path

# Used only during an explicitly delimited segment inside a fresh network-disabled worker.
def capture_gb49(tag,logits,left,right):
    from pathlib import Path
    if not Path("/tmp/gb49-"+tag).is_file():
        return
    import numpy as np
    with open("/tmp/gb49-"+tag+".bin","ab") as f:
        for field in (left,right):
            np.save(f,field.detach().cpu().numpy(),allow_pickle=False)
        np.save(f,logits.detach().float().cpu().numpy(),allow_pickle=False)

def main():
    here=Path(__file__).resolve().parent
    fn=Path(sys.argv[1])
    dst=Path(sys.argv[2])
    src=fn.read_bytes()
    sha=hashlib.sha256(src).hexdigest()
    own=Path(__file__).read_text()
    helper=own[own.index("def capture_gb49("):own.index("def main():")]
    # Hook before top-k or any sampling-specific change to the scores.
    if fn.name=="prompt_logprob.py":
        assert sha=="036b982086001ce26478275975e00553dcd4907505b50f1e3b58bdd1c8bd1f1f"
        point="        prompt_logits = logits_fn(prompt_hidden_states[start_idx:end_idx])"
        add='        capture_gb49("prefill",prompt_logits,prompt_token_ids[start_idx:end_idx],torch.tensor([start_idx,num_tokens]))'
    else:
        assert fn.name=="sampler.py" and sha=="984b334c4d996550481d9bae4d9ccd57b3c208ad3fe1579d9c9f794e0be58b40"
        point="        input_ids = input_batch.input_ids[input_batch.logits_indices]"
        add='        capture_gb49("last",logits,input_ids,pos)'
    code=src.decode()
    assert code.count(point)==1
    out=code.replace(point,point+"\n"+add)+"\n"+helper
    compile(out,fn.name,"exec")
    dst.write_text(out)
    print("PATCH",fn.name,sha,hashlib.sha256(dst.read_bytes()).hexdigest())
if __name__=="__main__": main()
