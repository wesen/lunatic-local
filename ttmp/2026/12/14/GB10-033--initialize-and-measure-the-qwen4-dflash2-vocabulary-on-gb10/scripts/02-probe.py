"""Small stand-ins for direct trace rows and persistent dynamic token IDs."""
import runpy
from pathlib import Path

api=runpy.run_path(str(Path(__file__).with_name("02-analyze.py")))
rows=[]
for line in """BEGINROW warmup w 100 2 2 false
METRIC warmup w 2 2 0.003 0.009 1 0 7 0.012 4294967295
PROMPT w [1,9]
OUTPUT w [9,9]
BEGINROW code c 100 7 2 false
METRIC code c 2 7 0.002 0.04 2 4 14 0.042 4294967295
PROMPT c [1,6]
OUTPUT c [3,3,9,2,6,4,4]""".splitlines():
    api["add_case"](rows,line)
r=rows[1]
for a,b in ((r,-1),({**r,"output":[*r["output"][:-1],8]},6),({**r,"stop":7},7)):
    assert api["compare"](a,r)==b
print(api["summarize"]([r]))
# Two ring seats. Warmup installs 9 in place of 2. Prompt installs 6 in place of 7.
# 3,2,4,4 missing. 3 and second 4 occur after an earlier use.
api["coverage"]("example",(1,[1,2,7]),rows)
