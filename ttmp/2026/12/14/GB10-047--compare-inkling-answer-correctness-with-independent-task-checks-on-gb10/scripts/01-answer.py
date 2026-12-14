#!/usr/bin/env python3
"""Extract only the assistant text channel from one complete ID record per prompt."""
import sys,hashlib,json,time
from pathlib import Path
from tokenizers import Tokenizer

path=Path("/model/tokenizer.json")
print("TOKENIZER",hashlib.sha256(path.read_bytes()).hexdigest())
dec=Tokenizer.from_file(str(path))
controls={"<|message_model|>":200001,"<|content_thinking|>":200008,"<|content_text|>":200004,
          "<|end_message|>":200010,"<|content_model_end_sampling|>":200006}
for k,i in controls.items():
    print("CONTROL",k,dec.token_to_id(k))
    assert dec.token_to_id(k)==i
def answer(ids):
    words=[]
    phase=None
    for x in ids:
        if x in (200001,200010,200006):phase=None
        elif x==200008:phase="reasoning"
        elif x==200004:phase="answer"
        elif phase=="answer":words.append(x)
    return dec.decode(words,skip_special_tokens=False)

if sys.argv[1]=="check":
    ids=[200001,200008,12,200010,200001,200004]+dec.encode("617",add_special_tokens=False).ids+[200010,200006]
    assert answer(ids)=="617" and answer(ids[:4])==""
    print("PASS channel extraction",ids)
else:
    count=0
    for line in sys.stdin:
        if not line.startswith("RAW "):continue
        d=json.loads(line[4:])
        a=answer(d["ids"])
        d["answer"]=a
        print("RECORD",json.dumps(d,separators=(",",":")),flush=True)
        count+=1
    print("COUNT",count)
    assert count==40
