#!/usr/bin/env python3
"""Check the exact prefix shortcut and rank formula independently of the GPU."""
from collections import Counter
from itertools import product
from random import Random

def positions(keys, budget):
    rank, mask, prefix = budget, 0, 0
    for shift in range(24,-1,-8):
        counts = Counter((k>>shift)&255 for k in keys if k&mask==prefix)
        through = 0
        for i in sorted(counts,reverse=True):
            through += counts[i]
            if rank<=through:
                done = rank==through
                rank -= through-counts[i]
                prefix |= i<<shift
                break
        mask |= 255<<shift
        if done:break
    gt=eq=0
    out=[None]*budget
    for p,k in enumerate(keys):
        if k>prefix or (k==prefix and eq<rank):
            idx = gt+min(rank,eq)
            assert out[idx] is None
            out[idx]=p
        gt+=k>prefix
        eq+=k==prefix
    return out

def check(keys,budget):
    ref=sorted(sorted(range(len(keys)),key=lambda i:-keys[i])[:budget])
    assert positions(keys,budget)==ref

# Include every relative rank and tie pattern over four keys separated at different bytes.
total=0
for n in range(2,8):
    for keys in product((0x80000000,0xbf800000,0xbf800001,0xbf810000),repeat=n):
        for budget in range(1,n):
            check(keys,budget)
            total+=1
print("small",total)
rng=Random(20260811)
count=0
# Transition, warp, CTA and maximum context boundaries of the real case.
for n in (513,543,544,545,767,768,769,2047,2048,2049,16384,32768):
    for spread in (1,2,256,1<<16,1<<24,1<<30):
        check([0x80000000+rng.randrange(spread) for _ in range(n)],512)
        count+=1
print("full",count)
