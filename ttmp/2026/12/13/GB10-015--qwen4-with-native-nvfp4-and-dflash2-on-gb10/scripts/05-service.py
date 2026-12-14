#!/usr/bin/env python3
"""Compare page faults, reads and first-event latency against Q04's identical requests."""
from collections import defaultdict
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import runpy
import sys

here = Path(__file__).resolve().parent
reader = runpy.run_path(str(here.parents[1]/"GB10-011--gb10-validation-across-cuda-model-families/scripts/09-reduce.py"))["read"]
order = ["a1 plain","b1 df2","b2 df2","a2 plain"]

def references():
    refs = reader(here/"03-plain.txt")
    check(reader(here/"03-df2.txt"),refs)
    return refs

def check(rows,refs):
    for k,row in rows.items():
        suite,name,rep=k
        ref=refs[suite,name,0 if suite=="long" else rep]
        for field in ("request_sha256","digest","usage","finish"):
            assert ref[field]==row[field], (k,field,ref[field],row[field])
    assert set(refs)<=set(rows)

def reduce(path):
    refs=references()
    by_mode=defaultdict(list)
    parts=path.read_text().split("\nTRIAL ")[1:]
    with TemporaryDirectory(dir=here) as td:
        for part,expected in zip(parts,order,strict=True):
            header,body=part.split("\n",1)
            assert header==expected
            label,mode=header.split()
            p=Path(td)/(label+".txt")
            p.write_text(body)
            rows=reader(p,long_count=5)
            check(rows,refs)
            measures=[s.split() for s in body.splitlines() if s.startswith("MEASURE ")]
            assert [(s[1],s[2]) for s in measures]==[
                ("canary","0"),("long","0"),("follow","0"),("long","1"),("follow","1")]
            for _,name,rep,minor,major,reads,first,wall,req,digest,cache in measures:
                source=rows["long",name,int(rep)]
                assert req==source["request_sha256"] and digest==source["digest"]
                assert cache=="0" and float(wall)==source["wall_ms"] and str(source["first_ms"])==first
                assert all(n>=0 for n in map(int,(minor,major,reads)))
                print("EVENT",label,mode,name,rep,minor,major,reads,first,wall)
                if name!="canary":
                    by_mode[mode,name,int(rep)].append(tuple(map(float,(minor,major,reads,first,wall))))
            print("EQUAL",label,len(rows),len(refs))
    for (mode,name,rep),values in sorted(by_mode.items()):
        assert len(values)==2
        print("MEDIAN",mode,name,rep,*(round(median(col),6) for col in zip(*values,strict=True)))
    print("COLUMNS minor major read_bytes first_ms wall_ms")

if __name__=="__main__":
    if len(sys.argv)==1:
        print("Q04 identity",len(references()))
    else:
        reduce(Path(sys.argv[1]))
