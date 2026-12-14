"""Use the original 68-case checker, restricted to the five measured production symbols."""
from pathlib import Path
import gzip,hashlib,runpy,sys
s=Path(__file__).resolve().parent
base=runpy.run_path(str(s/"03-summary.py"))
data=(s/sys.argv[1]).read_bytes()
if sys.argv[1].endswith(".gz"):data=gzip.decompress(data)
print("INPUT",hashlib.sha256(data).hexdigest())
raw=data.decode()
assert raw.count("ERROR SUMMARY: 0 errors")==2
assert raw.count("RACECHECK SUMMARY: 0 hazards displayed (0 errors, 0 warnings)")==1
assert "test qwen4_indexer_decode_respects_rank_ties_and_partial_pools ... ok" in raw
samples=base["load"](raw,5)
for r in samples.values():assert set(r)=={"score_base","score_generic","score_decode","top_base","top_decode"}
base["report"](samples)
