"""Compare the incoming code paths against the first buildable local revision."""
import hashlib,subprocess
base="9ce565ee775e8e487afc2bd94ff631d555b9a2e9"
local="43ed07de0896ae25f42db94ab35f48ac8664dfef"
def contents(rev,name):
    return subprocess.check_output(["git","show",rev+":crates/cuda/"+name])
def section(data,a,b):
    i=data.index(a.encode()) if a else 0
    j=data.index(b.encode(),i) if b else len(data)
    return data[i:j]
print("UPSTREAM",base,"INTEGRATED",local)
for name,a,b in [
    ("src/runtime.rs","pub struct Stream {","impl Drop for Stream"),
    ("src/runtime.rs","pub struct DeviceBuffer {","pub struct HostMappedBuffer"),
    ("src/qwen4.rs","    fn launch_async_ple_prefill(","    fn launch_stage_entry("),
    ("src/qwen4.rs","    pub fn prefill_sampled_with_mtp(","    pub fn step_batch_sampled("),
    ("src/engine.rs","enum Q4PpCmd {","impl Drop for PpTpQwen4"),
    ("src/tp.rs","",""),
    ("cu/tp_comm.cu","",""),
    ("tests/pp_qwen4_parity.rs","fn qwen38_flash_next_pp_tp_end_to_end_parity(","fn bench_qwen38_exact_stage_256k_profile("),
]:
    left,right=[section(contents(rev,name),a,b) for rev in [base,local]]
    print(name,repr(a),len(left),hashlib.sha256(left).hexdigest(),hashlib.sha256(right).hexdigest())
    if name.startswith("tests/"):
        assert right.count(b", presence_penalty: 0.0")==1
        right=right.replace(b", presence_penalty: 0.0",b"")
        print("Removed one zero presence penalty in local test for text comparison")
    assert left==right,name
print("Compared all regions successfully")
