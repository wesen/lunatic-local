#!/usr/bin/env python3
"""Freeze 40 deterministic single-turn prompts and keys. No inputs depend on engine output."""
from pathlib import Path
import hashlib,json,random
r=random.Random(20260811)
here=Path(__file__).resolve().parent
cases=[]
def add(family,i,prompt,value):
    cases.append(dict(key=family+str(i),family=family,prompt=prompt,expected=value,limit=1024))
for i in range(10):
    a=r.randrange(120,940)
    b=r.randrange(19,89)
    d=r.randrange(14,95)
    divisor=r.randrange(11,24)
    expr,answer=[
        (f"{a} times {b}",a*b),
        (f"{a} times {b} minus {d}",a*b-d),
        (f"the remainder when {a} times {b} plus {d} is divided by {divisor}",(a*b+d)%divisor),
        (f"{a} squared minus {d} squared",a*a-d*d),
        (f"the sum of all multiples of {divisor} from {b} through {a}, inclusive",sum(x for x in range(b,a+1) if x%divisor==0)),
    ][i%5]
    add("arithmetic",i,f"Compute {expr}. Return just the base-ten integer. Do not include separators or a label.",answer)
    rows=[dict(id="A"+str(j),count=r.randrange(2,39),group=r.choice(["lake","hill","dune"])) for j in range(12)]
    rows[i]["group"]="lake"
    winner=max([x for x in rows if x["group"]=="lake"],key=lambda x:x["count"])
    while sum(x["group"]=="lake" and x["count"]==winner["count"] for x in rows)>1:
        winner["count"]+=1
    r.shuffle(rows)
    raw=json.dumps(rows,separators=(",",":"))
    add("json",i,"Find the item with the highest count among items whose group is lake. "
        "Return only a JSON object with the two keys id (string) and count (integer). "
        "No Markdown or explanation.\n"+raw,{k:winner[k] for k in ("id","count")})
    alphabet="abcdefghijkmnprstuvxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    codes=["-".join("".join(r.choice(alphabet) for _ in range(5)) for _ in range(3+i%3)) for _ in range(6)]
    j=(i*5)%6
    add("copy",i,f"Output the value of field {chr(65+j)} exactly, including case and hyphens. No label or other text.\n"+
        "\n".join(f"{chr(65+m)} = {v}" for m,v in enumerate(codes)),codes[j])
    # 100 observations, one target in each chronological decile across the ten tests.
    names=r.sample(range(100000,1000000),100)
    values=r.sample(range(100000,1000000),100)
    j=10*i+4
    ledger="\n".join(f"Record {k} has assigned value {v}." for k,v in zip(names,values,strict=True))
    add("retrieval",i,f"Use only the records below. Return the assigned value for record {names[j]}. "
        "Respond with only its six digits.\n"+ledger+f"\nWhich value belongs to record {names[j]}?",str(values[j]))
assert len(cases)==len({q["key"] for q in cases})==len({q["prompt"] for q in cases})==40
for name,items in [("00-cases.json",cases),("00-input.json",[{k:q[k] for k in ("key","prompt","limit")} for q in cases])]:
    data=(json.dumps(items,ensure_ascii=True,indent=1)+"\n").encode()
    p=here/name
    if p.exists():assert data==p.read_bytes()
    else:p.write_bytes(data)
    print("LOCK",name,hashlib.sha256(data).hexdigest())
print("PASS",len(cases),"prompts",len(cases)*1024,"maximum output tokens per arm")
