"""Compare user-facing text, reasoning and token accounting across the two OpenAI APIs."""
from pathlib import Path
import json,runpy,sys
here=Path(__file__).resolve().parent
read=runpy.run_path(str(next(here.parents[1].glob("GB10-050--*/scripts/05-reduce.py"))))["read"]
raw=read(sys.argv[1])

def extract(body,label):
    return [json.JSONDecoder().raw_decode(line.split(label+" ",1)[1])[0]
            for line in body.splitlines() if label+" {" in line]

def answer(label,text):
    if label=="structured":
        try:return json.loads(text)==dict(count=37,zone="eu")
        except json.JSONDecodeError:return False
    if label=="arithmetic":return text.strip()=="408"
    return None

seen=[]
requests={}
for part in raw.split("\nTRIAL ")[1:]:
    head,body=part.split("\n",1)
    assert "\nENDTRIAL "+head in body
    family,tree=head.split()
    seen.append((family,tree))
    for api,tag,labels in [
        ("chat","REPLY",["arithmetic","structured","reasoning"]),
        ("responses","RESPONSE",["arithmetic","limit","reasoning"])]:
        rows=extract(body,tag)
        assert len(rows)==6
        for j,label in enumerate(labels):
            pair=rows[2*j:2*j+2]
            assert [r["stream"] for r in pair]==[False,True]
            outcomes=[]
            for r in pair:
                k=family,api,label,r["stream"]
                assert requests.setdefault(k,r["request_sha256"])==r["request_sha256"]
                u=r["usage"]
                if api=="chat":
                    assert r["name"]==label
                    content=r["text"]
                    reason=r["reasoning_chars"]
                    key=r["digest"],reason,r["finish"],u["completion_tokens"]
                    inputs=u["prompt_tokens"]
                else:
                    assert r["family"]==family
                    content="".join(txt for channel,txt in r["text"] if channel=="message")
                    reason=sum(len(txt) for channel,txt in r["text"] if channel=="reasoning")
                    key=r["text"],reason,r["status"],u["output_tokens"]
                    inputs=u["input_tokens"]
                outcomes.append(key)
                if not r["stream"] or outcomes[0]!=key:
                    print(family,tree,api,label,"stream",r["stream"],"input",inputs,"output",key[-1],
                          key[-2],"reason_chars",reason,"correct",answer(label,content),"marker",
                          any(s in content for s in ["<think>","</think>"]),"content",repr(content))
            print("PARITY",family,tree,api,label,outcomes[0]==outcomes[1])
assert seen==[(f,t) for f in ("dense","moe") for t in ("merge50","chat51")]
