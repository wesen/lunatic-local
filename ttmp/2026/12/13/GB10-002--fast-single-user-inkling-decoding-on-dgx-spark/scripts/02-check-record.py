#!/usr/bin/env python3
"""Validate the local record's cross-ticket links and reconstruct the denominator-sensitive ratios."""
from pathlib import Path
import re

doc = Path(__file__).resolve().parents[1]/"reference/02-running-benchmark-and-experiment-record.md"
paths = re.findall(r"\]\(((?!https?://|#)[^)\n]+)\)",doc.read_text())
for p in paths:
    path = doc.parent/p
    assert path.is_file(),p
    print("OK",p)
print("LINKS",len(paths))
for name,num,den in [
    ("direct_DFlash2_plain",124.93,48.05),
    ("short_DFlash2_DS",72.39605352639697,66.03220577751313),
    ("compact_direct_full",128.23,125.01),
    ("compact_short_full",74.988192,72.470184),
    ("compact_category_full",108.60,105.5375),
    ("projection_candidate_control",74.60077,74.47003),
    ("matched_category_compact_vllm",106.5125,84.425),
    ("followup_time_off_on",2414.166685,528.173540),
]:
    print(name,num,den,"ratio",num/den,"percent",100*(num/den-1))
print("matched output delta",24184-23684)
