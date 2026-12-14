#!/usr/bin/env python3
"""Account for concurrent PDL kernel spans once and expose unassigned gaps.
Usage: 02-nodes.py [01-nodes.json.gz]
"""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import mean, median
import sys


def account(g):
    """Bill overlapping intervals to the earliest start. This estimates active work, not stalls."""
    by_kernel = Counter()
    by_type = Counter()
    prev = 0
    draft = False
    raw = 0
    for name, a, b, x, y, z, reg, sm in g["nodes"]:
        assert 0 <= a <= b <= g["span_ns"]
        raw += b - a
        if a > prev:
            by_type["gaps"] += a - prev
        used = max(0, b - max(a, prev))
        prev = max(prev, b)
        if name == "ink2_df2_pack_taps":
            draft = True
        side = "draft" if draft else "target"
        by_kernel[(side, name, x if "gemm" in name else 0)] += used
        if name in ("ink2_rows_gemm_nt1","ink2_rows_gemm_nt2") and x == 12564:
            key = side + "_head"
        elif name.startswith(("ink2_nvfp4_w", "ink2_mxfp8_w")):
            key = "experts"
        elif name.startswith("ink2_rows_gemm_nt128_"):
            key = side + "_linear"
        elif "gqa" in name or "attn_ring" in name:
            key = side + "_attention"
        else:
            key = side + "_rest"
        by_type[key] += used
    assert draft and prev==g["span_ns"]
    assert sum(by_type.values())==g["span_ns"]
    assert sum(by_kernel.values())+by_type["gaps"]==g["span_ns"]
    return by_kernel,by_type,raw


def group_stats(group):
    cost=Counter()
    kernels=Counter()
    raw=0
    total=[g["span_ns"] for g in group]
    for g in group:
        k,c,r=account(g)
        kernels.update(k)
        cost.update(c)
        raw+=r
    return total,cost,kernels,raw


def report(graphs):
    print("All units ms. Span is the first node start to the last node end. Raw sums include overlaps.")
    labels = ["experts","target_linear","target_attention","target_head","target_rest",
              "draft_linear","draft_attention","draft_head","draft_rest","gaps"]
    print("width n mean median min max raw", *labels)
    groups=defaultdict(list)
    for g in graphs:
        groups[g["width"]].append(g)
    for key,group in [*sorted(groups.items()),("all",graphs)]:
        total,cost,kernels,raw=group_stats(group)
        n=len(group)
        assert set(cost)<=set(labels)
        print(key,n,*[round(t/1e6,5) for t in [mean(total),median(total),min(total),max(total),raw/n]],
              *[round(cost[x]/n/1e6,5) for x in labels])
    print("stage kernel x(only GEMM) mean_ms_per_round fraction_percent")
    for k,v in kernels.most_common():
        print(*k,round(v/n/1e6,6),round(100*v/sum(total),4))
    print("graphs",n,"nodes",sum(len(g["nodes"]) for g in graphs))
    print("mean_draft_ms",sum(v for k,v in cost.items() if k.startswith("draft"))/(n*1e6))
    print("raw_overcharge_ratio",raw/sum(total))
    print("trace_span_ms",sum(total)/1e6)


if __name__ == "__main__":
    f=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name("01-nodes.json.gz")
    with gzip.open(f) as fd:
        report(json.load(fd))
