#!/usr/bin/env python3
"""Audit JSONL properties separately from decoding speed. Report deviations instead of modifying output."""
from collections import Counter
from decimal import Decimal
import json,sys
from pathlib import Path

def unique_object(items):
    d=dict(items)
    if len(d)!=len(items):raise ValueError("duplicate property")
    return d

def reject_constant(s):
    raise ValueError(s)

def audit(r):
    raw=r["text"]
    assert not r["reasoning_chars"]
    lines=raw.splitlines()
    objects=[]
    invalid=[]
    for i,line in enumerate(lines,1):
        try:
            o=json.loads(line,parse_float=Decimal,parse_constant=reject_constant,object_pairs_hook=unique_object)
            if not isinstance(o,dict):raise ValueError("non-object")
        except ValueError:
            invalid.append(i)
            continue
        objects.append((i,o))
    print("OUTPUT",r["digest"],"n",r["usage"]["completion_tokens"],"finish",r["finish"],
          "complete",len(objects),"lines",len(lines),"invalid",invalid)
    expected=set("id model prompt_tokens completion_tokens decode_tok_s mtp_acceptance status tags".split())
    for field,pred in [
         ("fields",lambda i,o:set(o)==expected),
         ("id",lambda i,o:o.get("id")==f"RUN-{i:04d}"),
         ("model",lambda i,o:o.get("model")=="synthetic-model-"+"ab"[(i-1)%2]),
         ("tags",lambda i,o:o.get("tags")==["synthetic","fixture"]),
         ("status",lambda i,o:o.get("status")==("warn" if i%5==0 else "ok"))]:
        errs=[i for i,o in objects if not pred(i,o)]
        print(field,"mismatches",len(errs),"first",errs[:8])
    print("status_histogram",dict(Counter(o.get("status") for i,o in objects)))
    for f in ("prompt_tokens","completion_tokens","decode_tok_s","mtp_acceptance"):
        seq=[o.get(f) for _,o in objects]
        if not all(type(x) in (int,Decimal) for x in seq):
            print(f,"invalid_numeric_field")
            continue
        delta=[b-a for a,b in zip(seq,seq[1:])]
        print(f,"differences",Counter(map(str,delta)),"deviations_from_initial_step",
              [objects[i][0] for i,d in enumerate(delta,1) if d!=delta[0]][:15])
for file in sys.argv[1:]:
    counts=Counter()
    for line in Path(file).read_text().splitlines():
        if line.startswith("REPLY "):
            r=json.loads(line[6:])
            if r["name"]=="scenario_structured_jsonl":
                counts[r["digest"]]+=1
                if counts[r["digest"]]==1:audit(r)
    print("counts",dict(counts))
