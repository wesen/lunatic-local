#!/usr/bin/env python3
"""Check the paired reducer against recorded full token sequences before timed replays."""
import runpy
from pathlib import Path
here=Path(__file__).resolve().parent
api=runpy.run_path(str(here/"04-compare.py"))
runs,_=api["api"]["read"](here/"01-matrix.txt.gz")
table={"a1":runs["fill"],"b1":runs["combined"],"b2":runs["combined"],"a2":runs["repeat"]}
api["validate"](table)
table["b1"][1]["output"][0]^=1
try:
    api["validate"](table)
except AssertionError as e:
    assert e.args[0]==("b1","long_decode_aime26_01",0)
    print("REJECTED",e.args[0])
else:raise AssertionError("corruption accepted")
