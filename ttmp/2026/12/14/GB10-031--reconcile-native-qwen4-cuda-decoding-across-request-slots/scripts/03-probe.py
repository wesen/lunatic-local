"""Two identical inputs in both orders. Check row identity and per-launch seconds."""
from pathlib import Path
import runpy
api=runpy.run_path(str(Path(__file__).with_name("03-reduce.py")))
test="""BEGIN base build
BEGIN base primary
MODE batch
RESULT native code 0 0 1 2 [0,1]
RESULT pair code 0 1 1 2 [0,1]
RESULT pair struct 1 1 1 2 [2,3]
RESULT swapped struct 0 1 1 2 [2,3]
RESULT swapped code 1 1 1 2 [0,1]
RESULT clone code 0 1 1 2 [0,1]
RESULT clone code 1 1 1 2 [0,1]
END base primary"""
api["compare"](api["sections"](test)["base","primary"])
