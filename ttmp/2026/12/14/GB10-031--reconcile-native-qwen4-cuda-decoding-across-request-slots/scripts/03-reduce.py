#!/usr/bin/env python3
"""Split the recorded intervention table and distinguish fixed-shape from cross-shape invariants."""
from pathlib import Path
import gzip, json, subprocess, sys, tempfile
from collections import defaultdict

here=Path(__file__).resolve().parent
def sections(text):
    out={}
    group=None
    for line in text.splitlines():
        if line.startswith("BEGIN "):
            assert group is None
            _,variant,scenario=line.split()
            if scenario=="build":continue
            group=(variant,scenario)
            assert group not in out
            out[group]=[]
        elif line.startswith("END "):
            assert tuple(line.split()[1:])==group
            group=None
        elif group is not None:
            out[group].append(line)
    assert group is None
    return out

def compare(rows):
    modes={}
    for line in rows:
        if line.startswith("MODE "):
            mode=line.split()[1]
            assert mode not in modes
            modes[mode]=defaultdict(list)
        elif line.startswith("RESULT "):
            _,case,name,slot,rounds,pf,elapsed,ids=line.split(" ",7)
            modes[mode][case].append((name,int(slot),json.loads(ids),int(rounds),float(pf),float(elapsed)))
    assert modes
    for mode,examples in modes.items():
        ref={r[0]:r[2] for r in examples.get("native",[])}
        for case,tuples in examples.items():
            if case=="native":continue
            assert len({r[1] for r in tuples})==len(tuples)
            assert len({r[3:] for r in tuples})==1
            count=sum(len(r[2])-1 for r in tuples)
            step=tuples[0][-1]
            hits=sum(ref.get(r[0])==r[2] for r in tuples)
            # The pair is the control for permutations of the same row set.
            # An identical request repeated in the same batch is a within-shape check.
            if case in ("swapped","order","specorder"):
                match="spec" if case=="specorder" else "pair"
                keyed={r[0]:r[2] for r in examples[match]}
                same=all(keyed[k]==ids for k,_,ids,*_ in tuples)
                print("PERMUTE",mode,case,same)
            for name in sorted({r[0] for r in tuples}):
                ids=[tuple(r[2]) for r in tuples if r[0]==name]
                if len(ids)>1:print("DUPLICATE", mode,case,name,len(ids),len(set(ids)))
            print("RATE",mode,case,len(tuples),count,round(step,6),round(count/step,4),
                  "same_as_native",hits if ref else "no_ref")

def main(path, option):
    data=path.read_bytes()
    if path.suffix==".gz":data=gzip.decompress(data)
    runs=sections(data.decode())
    expected={"base":["primary","graph","mixed","sample"],"hc":["ablate"],"f32":["ablate"],
              "both":["primary","mixed","sample","sweep"]}
    if option == '--width':
        expected={k:["reference","twin","sweep"] for k in ("both","wide")}
    elif option == '--paired':
        expected={k:['primary','sample','reference','sweep'] for k in ('base','both')}
        expected['both'].extend(['narrow','no_m8','eager'])
    assert list(runs)==[(k,t) for k,v in expected.items() for t in v]
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        paths=[]
        for key,lines in runs.items():
            name="-".join(key)+".txt"
            print("TRIAL",*key)
            compare(lines)
            p=Path(tmp)/name
            p.write_text("\n".join(lines)+"\n")
            paths.append(p)
        sys.stdout.flush()
        # One process so ordinary-stream reference IDs survive between interventions.
        subprocess.run([sys.executable,here/"01-analyze.py",*paths],check=True)

if __name__=="__main__":
    assert sys.argv[2:] in ([],["--width"],["--paired"])
    main(Path(sys.argv[1]), sys.argv[2] if len(sys.argv)==3 else None)
