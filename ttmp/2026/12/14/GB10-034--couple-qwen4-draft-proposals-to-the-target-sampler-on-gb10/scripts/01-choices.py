#!/usr/bin/env python3
"""Reconstruct true greedy prefixes and compare first changes at the same starting positions."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
MASK = (1 << 64) - 1
STEP = 0x9E3779B97F4A7C15


def draw(seed, pos):
    # sample_seed() adds pos * STEP. ink2_sample_rows_f32 adds STEP once more.
    z = (seed + (pos + 1) * STEP) & MASK
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
    z ^= z >> 31
    return (z >> 40) / 16777216.


def read(path):
    groups = {}
    for line in path.read_text().splitlines():
        f = line.split()
        if not f:
            continue
        if f[0] == "GROUP":
            group = f[1]
            assert group not in groups
            groups[group] = []
        elif f[0] == "BEGINROW":
            _, kind, name, seed, limit, count, greedy = f
            assert greedy == "false"
            case = dict(kind=kind, name=name, seed=int(seed), limit=int(limit), count=int(count))
            groups[group].append(case)
        elif f[0] == "METRIC":
            assert f[2] == case["name"]
            case.update(n=int(f[4]), rounds=int(f[7]), acc=int(f[8]), stop=int(f[11]))
        elif f[0] in ("OUTPUT", "PROMPT"):
            tag, name, payload = line.split(" ", 2)
            assert name == case["name"]
            case[tag.lower()] = json.loads(payload)
        elif f[0] == "ENDGROUP":
            assert f[1] == group
            fpath = path.parent / (group+".bin.gz")
            payload = gzip.decompress(fpath.read_bytes())
            assert hashlib.sha256(payload).hexdigest()+"  "+group+".bin" in path.read_text()
            records = np.frombuffer(payload, dtype="<u4").reshape(-1,256)
            start = 0
            for row in groups[group]:
                end = start + row["rounds"]
                row["records"] = records[start:end]
                start = end
            assert len(records) == start
    return groups


def check(case):
    records = case["records"]
    prompt, output = case["prompt"], case["output"][:]
    assert len(prompt) == case["count"] and len(output) == case["n"]
    if case["stop"] < 2**32 - 1:
        output.append(case["stop"])
    else:
        assert len(output) == case["limit"]
    pos = 1
    assert int(records[:, 2].sum()) - len(records) == case["acc"]
    seen = {output[0]}
    for i, row in enumerate(records):
        first, w, n, slot, ns, short = map(int, row[:6])
        assert 1 <= n <= w <= 8 and first == pos and ns > 0
        assert slot == pos + len(prompt) - 1
        assert list(map(int,row[24:26])) == [case["limit"],len(prompt)]
        assert int(row[26]) + (int(row[27])<<32) == case["seed"]
        block, out = row[8:16], row[16:16+n]
        assert block[0] == output[first-1]
        assert list(block[1:n]) == list(out[:-1]) and (n==w or block[n]!=out[-1])
        assert list(out[:len(output)-pos]) == output[pos:pos+n]
        view = row[32:].view("<f4").reshape(7,32)
        scores, ids = view[:,:16], view[:,16:].astype(np.int32)
        assert np.isfinite(scores).all() and np.array_equal(ids,view[:,16:])
        assert np.all(ids>=0) and np.all(ids<248320)
        assert np.all(np.diff(np.sort(ids),axis=1)>0)
        assert np.all(ids[np.arange(7),scores.argmax(axis=1)] == block[1:])
        for j in range(min(w-1,n,len(output)-first)):
            target = int(out[j])
            yield (i, case["kind"], short, j, scores[j], ids[j],
                   [int(t) in seen for t in ids[j]], target, draw(case["seed"],first+j))
            seen.add(target)
        seen.update(map(int,out))
        pos += n
    assert pos >= len(output)


def table(rows):
    cols = zip(*rows, strict=True)
    return tuple(np.array(v) for v in cols)


def pick(values, ids, u, temperature):
    if not temperature:
        return ids[np.arange(len(ids)),values.argmax(axis=1)]
    # Stable descending with lower token ID first. Retain at least 95% of the local mass.
    ix = np.lexsort((ids,-values), axis=1)
    vals = np.take_along_axis(values,ix,axis=1)
    cumulative = np.cumsum(np.exp((vals-vals[:,0:1])/np.float32(temperature)),axis=1)
    cut = (cumulative < .95*cumulative[:, -1:]).sum(axis=1)
    row = np.arange(len(cumulative))
    x = cumulative[row,cut] * u.astype(np.float32)
    rank = np.minimum((cumulative < x[:,None]).sum(axis=1),cut)
    return ids[row,ix[row,rank]]


def effect(key, target, base, changed):
    # Until the first departure the recorded predecessor and all candidate scores are exact.
    # If the departure breaks an accepted prefix, all its remaining matches are lost.
    # If it repairs a rejection, credit one match. Subsequent predictions are unknown.
    first = np.flatnonzero(base != changed)
    first = first[np.unique(key[first],return_index=True)[1]]
    accepted = np.bincount(key, (base==target).astype(np.int32))
    is_break = base[first] == target[first]
    breaks = first[is_break]
    fixed = int((changed[first] == target[first]).sum())
    starts = np.flatnonzero(np.r_[True, np.diff(key)!=0])
    length = accepted[key[breaks]] - (breaks - starts[np.searchsorted(key[starts],key[breaks])])
    assert np.all(length>=1)
    return int(len(first)), int(len(breaks)), int(length.sum()), fixed, fixed-int(length.sum())


def compare(cases, key):
    seq, lower = [], 0
    for case in cases:
        rows = list(check(case))
        if case["kind"] == "warmup":
            continue
        seq.extend((lower+r[0],*r[1:]) for r in rows)
        lower += case["rounds"]
    k, kind, short, index, v, ids, seen, target, u = table(seq)
    base = pick(v,ids,u,0)
    ok = base==target
    rank = (np.take_along_axis(ids,np.argsort(-v,axis=1,kind="stable"),axis=1)==target[:,None])
    print("GROUP",key,"rounds",lower,"events",len(k),"hits",ok.sum(),"acceptance",ok.mean(),
          "target in top16",rank.sum(),"recoverable",rank.sum()-ok.sum())
    print("RANK",key,*rank.sum(axis=0),"outside",len(k)-rank.sum())
    print("policy category observed changes broken_prefixes lost_matches repaired lower_delta lower_pct_per_produced")
    fixed_choice = { (0.,0.): 0 }
    for penalty in (0.,.5,1.):
        for temperature in (0.,.3,.6):
            if temperature==penalty==0:
                continue
            test = pick(v-seen.astype(np.float32)*np.float32(penalty),ids,u,temperature)
            for tag in ["all", *sorted(set(kind))]:
                m = kind==tag if tag!="all" else np.ones(len(k),dtype=bool)
                counts = effect(k[m],target[m],base[m],test[m])
                if tag == "all":
                    fixed_choice[(penalty,temperature)] = counts[-1]
                print(f"p{penalty}t{temperature}",tag,int(m.sum()),*counts,
                      round(100*counts[-1]/(int(ok[m].sum())+len(np.unique(k[m]))),5))
    for tag in sorted(set(kind)):
        for is_short in sorted(set(short[kind==tag])):
            m=(kind==tag)&(short==is_short)
            print("TARGET",tag,"short",is_short,"events",int(m.sum()),"hits",ok[m].sum(),
                  "within",rank[m].sum(),"p",ok[m].mean())
    for j in range(7):
        m=index==j
        print("STEP",j,int(m.sum()),int(ok[m].sum()),int(rank[m].sum()))
    return fixed_choice


def selftest():
    # SplitMix64 reference first output at state zero, then wrap at a generated-token boundary.
    assert draw(0,0) == 0xe220a8/16777216 and draw((-STEP)&MASK,1)==draw(0,0)
    assert effect(np.array([0,0,0,2,4,4,7]),np.array([1,2,3,4,8,9,2]),
                  np.array([1,2,0,0,8,9,0]),np.array([0,2,3,4,8,1,1]))==(4,2,3,1,-2)
    x = np.array([[1.,0.],[1.,1.],[1.,1.]],dtype=np.float32)
    ids = np.array([[0,1],[1,0],[1,0]])
    assert list(pick(x,ids,np.array([0,.5,.501]),.6))==[0,0,1]
    print("PASS SplitMix high bits, uint64 wrap, first-departure accounting, ties and CDF")


if __name__ == "__main__":
    selftest()
    if len(sys.argv)>1:
        chosen = None
        for name, cases in read(Path(sys.argv[1])).items():
            results = compare(cases,name)
            if name == "fit":
                chosen = max(results,key=results.get)
            assert chosen is not None
            print("PRESPECIFIED",name,chosen,results[chosen])
