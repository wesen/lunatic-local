"""Control: keep the allocation and copy source alive, but order the transfer on ple_stream."""
from pathlib import Path
import hashlib
p=Path("crates/cuda/src/qwen4.rs")
assert hashlib.sha256(p.read_bytes()).hexdigest()=="5e0154079dd4e7c7a3417e1c75f8fb1610f239fad359a570f44c6bb004f2998a"
s=p.read_text()
i=s.index("    fn launch_async_ple_prefill(")
j=s.index("    fn launch_stage_entry(",i)
old=s[i:j]
probe=old
for a,b in [
    ("Result<Option<DeviceBuffer>>","Result<Option<(DeviceBuffer, Vec<i32>)>>"),
    ("d_rows_all.write(0, bytemuck::cast_slice(&local_rows))?;",
     "d_rows_all.write_async(0, bytemuck::cast_slice(&local_rows), &self.ple_stream)?;"),
    ("Ok(Some(d_rows_all))","Ok(Some((d_rows_all, local_rows)))")]:
    assert probe.count(a)==1
    probe=probe.replace(a,b)
assert s.count("let _ple_bulk = self.launch_async_ple_prefill(")==3
p.write_text(s[:i]+probe+s[j:])
