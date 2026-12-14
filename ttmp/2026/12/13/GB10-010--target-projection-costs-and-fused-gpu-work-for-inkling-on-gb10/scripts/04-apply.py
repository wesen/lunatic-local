#!/usr/bin/env python3
"""Apply the measured 4-way projection to an isolated experiment only."""
from pathlib import Path
import subprocess
assert Path(".probe-root").is_file()
p=Path("crates/cuda/cu/inkling2_norm_res.cu")
q=Path("crates/cuda/src/runner.rs")
src=p.read_text()
s=q.read_text()
assert "gb_ctrl_4" not in src+s
gen=subprocess.check_output(["python3",str(Path(__file__).with_name("01-group.py"))],text=True)
four=gen[gen.index("LF_KERNEL(gb_ctrl_4,"):]
# One executable for either path, choose before the graphs are captured.
for z in (1,3):
    old=f'self.launch("ink2_ctrl_up_rows8_fp8", [n_rows as u32, up_gy, {z}], [256, 1, 1], &mut cf)?;'
    assert s.count(old)==1
    s=s.replace(old,f'''if h == 2304 && lc.gate_rank == 64 && n_rows <= 16 && !env_flag("GB10_ORIGINAL_CTRL") {{
                        self.launch("gb_ctrl_4", [n_rows as u32, 36, {z}], [256, 1, 1], &mut cf)?;
                    }} else {{
                        {old}
                    }}''')
assert s.count('| "ink2_ctrl_up_rows8_fp8"')==1
s=s.replace('| "ink2_ctrl_up_rows8_fp8"', '| "ink2_ctrl_up_rows8_fp8"\n            | "gb_ctrl_4"')
p.write_text(src+"\n"+four)
q.write_text(s)
