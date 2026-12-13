"""Instrument the disposable clone after the timing tests. Use counts only."""
from pathlib import Path
p=Path("repo/crates/cuda/cu/inkling2_moe_sm120.cu")
s=p.read_text()
start=s.index("LF_KERNEL(ink2_nvfp4_w2_m8,")
pos=s.index("    const uint32_t bi = blockIdx.x;",start)
p.write_text(s[:pos]+r'''    if (blockIdx.x == 0 && blockIdx.y == 0 && threadIdx.x == 0) {
        int second = 0, hits = 0;
        for (unsigned j = 0; j < tot_b; ++j) {
            if (j && (bdesc[j] & 1023u) == (bdesc[j+1] & 1023u)) ++second;
            hits += bdesc[j+1] >> 20;
        }
        printf("ROUTE %d %u %d %d\n",a.tokens,tot_b,second,hits);
    }
'''+s[pos:])
