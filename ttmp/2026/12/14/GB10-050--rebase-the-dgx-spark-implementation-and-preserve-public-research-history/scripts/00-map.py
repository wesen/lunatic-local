"""Run at repository root. Match preserved subjects in order and verify all old research files."""
import csv, subprocess
from pathlib import Path
here=Path(__file__).resolve().parent
old="3b3fc97b35c64f1d2980006cc24f518d61032932"
new="2f366c82afd8957118ec0a5f4e38f74fd9995d72"
before="b154a019fab30860fb948369104423c4e611c0a9"
after="9c58a246f85e95060c360514bb46f8bbdbb7964a"
def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()
def subjects(base,tip):
    assert git("rev-list","--count","--merges",base+".."+tip)=="0"
    return [line.split("\t",1) for line in git("log","--reverse","--format=%H%x09%s",base+".."+tip).splitlines()]
a,b=subjects(old,before),subjects(new,after)
assert len(a)==len(b)
assert git("rev-parse",before+":ttmp")==git("rev-parse",after+":ttmp")
with (here/"00-map.tsv").open("w") as f:
    print("v045","v047","subject",sep="\t",file=f)
    for (x,s),(y,t) in zip(a,b):
        assert s==t
        print(x,y,s,sep="\t",file=f)
def stats(base,tip):
    return {path:(ins,outs) for ins,outs,path in (s.split("\t",2) for s in git("diff","--no-renames","--numstat",base,tip).splitlines())}
up=stats(old,new)
local=stats(old,before)
rebased=stats(new,after)
overlap=sorted(set(up)&set(local))
assert overlap==(here/"00-overlap.txt").read_text().splitlines()
with (here/"00-conflicts.tsv").open() as f: rows=list(csv.DictReader(f,delimiter="\t"))
for r in rows:
    assert sum(x.startswith(r["original"]) for x,_ in a)==1
    assert r["path"] in overlap
with (here/"00-impact.tsv").open("w") as f:
    print("path","up+","up-","before+","before-","replayed+","replayed-","conflict_regions",sep="\t",file=f)
    for path in overlap:
        print(path,*up[path],*local[path],*rebased.get(path,(0,0)),sum(int(r["regions"]) for r in rows if r["path"]==path),sep="\t",file=f)
print("replayed",len(a),"ticket_tree",git("rev-parse",after+":ttmp"))
print("overlap",len(overlap),"conflicting commits",len(set(r["original"] for r in rows)),"paths",len(set(r["path"] for r in rows)),"regions",sum(int(r["regions"]) for r in rows))
