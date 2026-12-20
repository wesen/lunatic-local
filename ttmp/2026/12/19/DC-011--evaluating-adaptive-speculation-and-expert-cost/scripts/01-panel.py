"""Paired single-slot pilot. Run in a dedicated directory next to the Spark binary."""
import hashlib, json, subprocess, time, urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/hemingkx/Spec-Bench/fd2c1cd7d2201ef71db4c5f4e455008f017967bf/data/spec_bench/question.jsonl"
DIGEST = "4b6d33e79484f9841c487ee87d1cf6aa8c6066f61d5d482ff09e5a007fafdf04"
ARMS = ["plain", "base", "native", "eight", "confidence", "groups"]

def control(*args):
    return json.loads(subprocess.check_output([
        "./lunatic-local", "programs", "--socket", SOCKET, *args]))

def run(prompt):
    payload = dict(model="q4", messages=[dict(role="user", content=prompt)],
                   temperature=0.0, seed=42, max_tokens=64, reasoning_effort="none")
    req = urllib.request.Request("http://127.0.0.1:18764/v1/chat/completions",
        json.dumps(payload).encode(), {"Content-Type": "application/json"})
    start = time.perf_counter_ns()
    with urllib.request.urlopen(req, timeout=120) as response:
        res = json.load(response)
    ns = time.perf_counter_ns()-start
    choice,usage = res["choices"][0],res["usage"]
    digest = hashlib.sha256(json.dumps(choice["message"],sort_keys=True).encode()).hexdigest()
    return dict(ns=ns, sha=digest, finish=choice.get("finish_reason"),
                prompt=usage["prompt_tokens"], cached=usage.get("prompt_tokens_details",{}).get("cached_tokens"),
                tokens=usage["completion_tokens"])

def main(file, paired):
    data=Path(file).read_bytes()
    assert hashlib.sha256(data).hexdigest()==DIGEST
    cases={}
    for line in data.splitlines():
        row=json.loads(line)
        cases.setdefault(row["category"],row)
    assert not control("list")
    for idx,(category,row) in enumerate(cases.items()):
        # Shift which arm runs first, then reverse the order for the second measurement.
        x=idx%len(ARMS)
        order=ARMS[x:]+ARMS[:x]
        phases=[("forward",order),("reverse",order[::-1])]
        if not paired:
            phases.insert(0,("warm",order))
        for phase,arms in phases:
            for arm in arms:
                if arm!="base": control("attach","policy","dc-"+arm+".json")
                try:
                    if paired:
                        prime=run(row["turns"][0])
                        print(json.dumps(dict(category=category,id=row["question_id"],arm=arm,
                                              phase="prime-"+phase,**prime)),flush=True)
                        # Reattach for fresh per-request decision counts, outside timing.
                        if arm!="base":
                            control("replace","policy","dc-"+arm+".json")
                    record=run(row["turns"][0])
                    if arm!="base":
                        stats=control("inspect","policy")
                        record.update(calls=stats["calls"],decisions=stats["counts"],lost=stats["lost"])
                    print(json.dumps(dict(category=category,id=row["question_id"],
                                          arm=arm,phase=phase,**record)),flush=True)
                finally:
                    if arm!="base": control("detach","policy")

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions")
    parser.add_argument("--prime",action="store_true")
    parser.add_argument("--socket",default="private/operator11.sock")
    args=parser.parse_args()
    SOCKET=args.socket
    main(args.questions,args.prime)
