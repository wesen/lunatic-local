#!/usr/bin/env python3
"""Check the source of the Rust bound without initializing a CUDA device."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
p=Path("crates/cuda/src/qwen4_runner.rs")
src=p.read_text()
s=src[src.index("const MAX_VERIFY_W:"):src.index("#[derive(Clone, Copy, Hash, PartialEq, Eq)]")]
s="\n".join(line for line in s.splitlines() if not line.startswith(("const SAMPLE_STEP:", "const BATCH_BUCKETS:")))
assert "fn native_qwen4_verification_covers_active_slots()" in s
with TemporaryDirectory(dir=Path(__file__).resolve().parent) as d:
    test=Path(d)/"shapes"
    subprocess.run(["rustc","+1.90.0","--edition","2021","--test","-","-o",str(test)],input=s,text=True,check=True)
    subprocess.run([str(test)],check=True)
for s in ("eff_chunk.max(verification_rows(n_slots, true))","eff_chunk.max(max_spec_m)",
          "max_spec_m.min(256)","let max_spec_m = verification_rows(n_slots, dflash2.is_some())"):
    assert s in src,s
print("Binding of the launch capacity to target, draft and logit allocations verified")
