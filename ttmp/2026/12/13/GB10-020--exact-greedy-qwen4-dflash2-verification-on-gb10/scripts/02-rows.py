#!/usr/bin/env python3
"""Extend the original one-row FP8 dot product to each verified token in the isolated test tree."""
from pathlib import Path

assert Path(".probe-root").is_file()
p=Path("crates/cuda/src/qwen4_runner.rs")
s=p.read_text()
i=s.index('    fn launch_hc_mix(')
j=s.index('        } else if m <= 16 && hc_dim == 8192',i)
a=s[i:j]
a=a.replace('        m: usize,','        m: usize,\n        verify_rows: bool,')
a=a.replace('if m == 1 && !env_flag("Q4_NO_HC_DOWN_M1")','if (m == 1 || verify_rows) && !env_flag("Q4_NO_HC_DOWN_M1")')
a=a.replace('                    m: 1,','                    m: m as i32,')
a=a.replace('div_ceil(4), 2, 1]','div_ceil(4), 2, m as u32]')
assert 'verify_rows)' in a and '2, m as u32]' in a
s=s[:i]+a+s[j:]
for field in ('lw.attn_hc','lw.mlp_hc','self.weights.head_hc'):
    old='self.launch_hc_mix(&'+field+', m, '
    assert s.count(old)==1
    s=s.replace(old,old+'spec_verify && !batched, ')
p.write_text(s)
p=Path("crates/cuda/cu/qwen4_hc_ple.cu")
s=p.read_text()
i=s.index('LF_KERNEL(q4_hc_down_m1_fp8')
j=s.index('\n}',i)+2
a=s[i:j].replace('a.xn_bf16 + k_beg','a.xn_bf16 + (int64_t)blockIdx.z * K + k_beg').replace('(int64_t)sk * N + row','((int64_t)sk * a.m + blockIdx.z) * N + row')
assert a.count('blockIdx.z')==2
p.write_text(s[:i]+a+s[j:])
