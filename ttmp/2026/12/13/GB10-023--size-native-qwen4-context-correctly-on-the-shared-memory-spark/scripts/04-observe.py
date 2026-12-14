#!/usr/bin/env python3
"""Record GPU, system memory and selected capacity together at the actual admission point."""
from pathlib import Path
assert Path(".probe-root").exists()
p=Path("crates/cuda/src/runtime.rs")
s=p.read_text()
marker="    pub fn compute_capability"
assert s.count(marker)==1
p.write_text(s.replace(marker,'''    pub fn integrated_probe(&self) -> Result<i32> {
        self.attr(sys::CUdevice_attribute::CU_DEVICE_ATTRIBUTE_INTEGRATED)
    }
'''+marker))
p=Path("crates/cuda/src/qwen4_runner.rs")
s=p.read_text()
for label,marker,free in [
        ("initial","        let weights = Qwen4Weights::load(","free_before"),
        ("weights","        let max_pools = slot_ctx_cap.","ctx.mem_info()?.0"),
        ("scratch","        let vram_used = total_vram.","free_end")]:
    line='''        {
            let host = std::fs::read_to_string("/proc/meminfo")?;
            let kb = |k:&str| host.lines().find(|l|l.starts_with(k)).unwrap().split_whitespace().nth(1).unwrap().parse::<usize>().unwrap()*1024;
            println!("MEM LABEL integrated={} free_gpu={} total_gpu={} free_os={} avail_os={} cached={}",dev.integrated_probe()?,FREE,total_vram,kb("MemFree:"),kb("MemAvailable:"),kb("Cached:"));
        }
'''.replace('LABEL',label).replace('FREE',free)
    if label=="weights":
        line+='''        println!("ADMIT budget={free_after_w} cap={slot_ctx_cap} requested={ctx_len} fit={max_ctx_fit} slots={n_slots} fixed={fixed_per_slot} kv={kv_bytes_per_tok} reserve={scratch_reserve} available={avail_for_slots}");
'''
    assert s.count(marker)==1
    s=s.replace(marker,line+marker)
p.write_text(s)
