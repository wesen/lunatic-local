"""Compare the output identities and routing invariants in both dispatch modes."""
from ast import literal_eval
from pathlib import Path
import re

def collect(path):
    lines=path.read_text().splitlines()
    assert lines[-1]=="PASS"
    counts,stream=[literal_eval(line) for line in lines if line.startswith("{")]
    assert counts["counts"]["errors"]["0"]==0
    assert stream["queued"]+stream["lost"]==stream["calls"]
    assert stream["lost"]>0
    outputs={}
    metrics={}
    for line in lines:
        if " ('" not in line or line.startswith("{"):continue
        name=line.split()[0]
        outputs[name]=re.findall(r"\('([0-9a-f]+)', (\d+),",line)
        if " rows " in line:
            fields=line.split(" rows ")[1].split()
            rows=int(float(fields[0]))
            values=dict(zip(fields[1::2],map(float,fields[2::2])))
            assert values["hits"]==rows*8 and values["errors"]==0
            if name.startswith("biased"):assert values["expert0"]==rows
            metrics[name]=(rows,values)
    assert outputs["off"]==outputs["count"]==outputs["stream"]==outputs["detached"]
    assert outputs["changed"]!=outputs["off"]
    assert outputs["zero-small"]==outputs["base-small"]==outputs["restored"]
    assert metrics["base-long"][1]["split"]>64
    assert metrics["base-small"][1]["split"]==0
    return outputs,metrics,counts["counts"]

root=Path(__file__).parent
graph=collect(root/"spark.log")
direct=collect(root/"direct.log")
assert graph==direct
print("matched",len(graph[0]),"scenarios,",len(graph[1]),"route samples,",graph[2])
