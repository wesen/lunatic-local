#!/usr/bin/env python3
"""Hash the exact upstream dispatch rules and put the measured costs in comparable units."""
import hashlib,subprocess,sys
from pathlib import Path
up=Path(sys.argv[1])
ref="c64a4600f9603ab41c2455845907d754b33c495b"
def get(*args):
    return subprocess.check_output(["git","-C",up,*args])
moe="src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/"
sw="src/ops/softmax_attention/sliding_window/"
other=get("rev-parse","dc60e8e9").decode().strip()
print("COMPARED",ref,other)
assert get("diff","--stat",ref,other,"--",moe,sw)==b""
for path in (sw+"plan.cpp",moe+"h2048_i512_e256_k8.h",moe+"h2048_i512_e256_k8.cu"):
    src=get("show",ref+":"+path)
    print("SHA",hashlib.sha256(src).hexdigest(),len(src),path)
print("published_decode_per_wave",8191/32.72,"output_per_step",8191/1157,"warm_equivalent",8191/1157/.02819)
for width,r,ms in ((8,1336,33.145),(16,939,40.218)):
    print(width,"committed",8191/r,"ms_per_round",ms,"required_for_wave_ms",1000*32.72/r,
          "minimum_commit_at_current_ms",ms*8.191/32.72)
# Read the paired trace reduction. Model each descriptor as three packed matrices and one scale per 16 weights.
here=Path(__file__).resolve().parent
for line in (here/"04-account.txt").read_text().splitlines():
    if line.startswith("structured ") and " GBps " in line:
        _,w,d,_,n,_,gb,_,t,_,rate=line.split()
        print("width",w,"dense",d,"n",n,"percent_of_stream",round(100*float(rate)/235.77,3),
              "stream_estimate_ms",round(float(gb)/235.77*1000,4),
              "difference_ms",round(float(t)-float(gb)/235.77*1000,4))
