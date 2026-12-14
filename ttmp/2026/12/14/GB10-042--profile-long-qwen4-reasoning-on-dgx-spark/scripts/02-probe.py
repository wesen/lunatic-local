#!/usr/bin/env python3
"""Two rounds spanning the dense boundary, clipped at the cap or at EOS."""
from pathlib import Path
import runpy
api=runpy.run_path(str(Path(__file__).with_name("02-timeline.py")))
row=dict(count=2046,emitted=6,n=6,stop=api["NO_STOP"],limit=6,rounds=2,acc=5,draft=8,verify=.05,first=2,
         timeline=[(1,2,2,2048,True,False,20000000),(3,8,5,2053,False,False,50000000)])
for case in [row,dict(row,n=5,stop=15)]:
    data=api["validate"](case)
    api["report_group"]("probe",data)
    assert sum(r[3] for r in data)==case["n"]-1
for key in ("n","acc","draft","rounds","count"):
    try:api["validate"](dict(row,**{key:row[key]+1}))
    except AssertionError:print("REJECTED",key)
    else:raise AssertionError(key)
