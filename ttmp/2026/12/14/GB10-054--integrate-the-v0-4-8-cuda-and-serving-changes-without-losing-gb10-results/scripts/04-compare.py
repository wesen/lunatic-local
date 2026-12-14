"""Check normalized API content and accounting. The elapsed time belongs only to the follow-up."""
from pathlib import Path
from collections import Counter
import json, runpy, sys
base = Path(__file__).resolve().parents[2]
read = runpy.run_path(str(next(base.glob("GB10-050--*/scripts/05-reduce.py"))))["read"]

def records(body, label):
    return [json.JSONDecoder().raw_decode(line.split(label+" ", 1)[1])[0]
            for line in body.splitlines() if label+" {" in line]

def canonical(api, row):
    u = row["usage"]
    if api == "chat":
        return (row["digest"], row["reasoning_chars"], row["finish"], u["prompt_tokens"],
                u["completion_tokens"]), row["text"]
    reason = sum(len(t) for k,t in row["text"] if k in ("reasoning","thinking"))
    content = "".join(t for k,t in row["text"] if k in ("text","message"))
    return (row["text"], reason, row["status"], u["input_tokens"], u["output_tokens"]), content

def reduce(raw, trees, families):
    totals, inputs, reference = Counter(), {}, {}
    seen = []
    for part in raw.split("\nTRIAL ")[1:]:
        head, body = part.split("\n",1)
        assert "\nENDTRIAL "+head in body, head
        family, tree = head.split()
        seen.append((family, tree))
        specs = [("chat", "REPLY", ["arithmetic", "structured", "reasoning"]),
                 ("responses", "RESPONSE", ["arithmetic", "limit", "reasoning"])]
        if family.startswith("q4-"):
            specs.append(("messages", "MESSAGE", ["disabled","enabled"]))
        for api,tag,names in specs:
            rows = records(body, tag)
            assert len(rows) == 2*len(names), (head, tag, len(rows))
            for j,name in enumerate(names):
                pair = rows[2*j:2*j+2]
                assert [r["stream"] for r in pair] == [False,True]
                results = []
                for r in pair:
                    key = family, api, name, r["stream"]
                    if api == "chat":
                        assert r["name"] == name
                    else:
                        assert r["family"] == family
                    if api == "messages":
                        assert r["thinking"]["type"] == name
                    assert inputs.setdefault(key, r["request_sha256"]) == r["request_sha256"]
                    out, text = canonical(api, r)
                    results.append(out)
                    marker = any(s in text for s in ("<think>", "</think>"))
                    same = reference.setdefault(key, out) == out
                    totals[tree,api,"requests"] += 1
                    totals[tree,api,"base_match"] += int(same)
                    totals[tree,api,"marker"] += int(marker)
                    ok = None
                    if name in ("arithmetic","disabled"):
                        ok = text.strip() == "408"
                    if name == "structured":
                        try:
                            ok = json.loads(text) == dict(count=37,zone="eu")
                        except ValueError:
                            ok = False
                    if ok is not None:
                        totals[tree,api,"graded"] += 1
                        totals[tree,api,"correct"] += int(ok)
                    if not r["stream"] or results[0]!=out:
                        print("ROW", head, api, name, r["stream"], "same_as_first", same,
                              "stop_in_out_reason", out[2],out[3],out[4],out[1],
                              "marker",marker,"correct",ok,"text",repr(text))
                    if not same:
                        print("CHANGE",tree,*key)
                totals[tree,api,"pairs"] += 1
                totals[tree,api,"stream_match"] += int(results[0]==results[1])
                if results[0]!=results[1]:
                    print("DIFF",head,api,name,results)
        if family.startswith("q4-"):
            row, = records(body,"FOLLOW")
            key = family, "follow"
            hashes = row["first"], row["second"]
            assert inputs.setdefault(key,hashes) == hashes
            print("FOLLOW",head,len(row["chunks"]),row["usage"]["completion_tokens"],row["elapsed_ms"])
    assert seen == [(f,t) for f in families for t in trees], seen
    for tree,api in sorted({(t,a) for t,a,_ in totals}):
        print("TOTAL",tree,api,*[k+"="+str(v) for (t,a,k),v in totals.items() if t==tree and a==api])

if __name__=="__main__":
    reduce(read(sys.argv[1]), ["pre54","merge54"], ["dense","moe","flint","q4-plain","q4-df2"])
