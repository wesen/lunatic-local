#!/usr/bin/env python3
"""Recover all forty request IDs independently, one new token per case. No timings."""
import hashlib,json,runpy,sys,urllib.request
from pathlib import Path
here=Path(__file__).resolve().parent
client=here/"01-types.py" if len(sys.argv)==1 else Path(sys.argv[1])
for key,category,prompt in runpy.run_path(str(client))["prompts"]():
    if len(sys.argv)>1:
        assert "\0" not in key+prompt
        print(key,prompt,sep="\0",end="\0")
        continue
    body=dict(model="thinkingmachines/Inkling-2-Mini",messages=[dict(role="user",content=prompt)],temperature=0,
              max_tokens=1,chat_template_kwargs=dict(reasoning_effort="none",enable_thinking=False),
              stream=False,return_token_ids=True)
    req=urllib.request.Request("http://127.0.0.1:18671/v1/chat/completions",data=json.dumps(body).encode(),
                               headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=120) as r:reply=json.load(r)
    ids=reply["prompt_token_ids"]
    assert len(ids)==reply["usage"]["prompt_tokens"]
    print("VLLM_IDS",key,json.dumps(ids,separators=(",",":")),flush=True)
