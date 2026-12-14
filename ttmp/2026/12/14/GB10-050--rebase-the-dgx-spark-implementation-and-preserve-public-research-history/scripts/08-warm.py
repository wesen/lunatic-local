"""Read the actual Qwen4 n-gram weights after load, then reuse the GB10-011 streaming client."""
import os, struct, json, time, subprocess, sys
from pathlib import Path

# From GB10-015's 04-memory.py. Keep its timestamped long-retrieval test unchanged.
def counters(pid):
    stats=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
    io=Path(f"/proc/{pid}/io").read_text().splitlines()
    [read]=[int(row.split()[1]) for row in io if row.startswith("read_bytes:")]
    return int(stats[7]),int(stats[9]),read

def delta(before,after):
    return [a-b for b,a in zip(before,after)]

def warm(load):
    start=time.monotonic_ns()
    before=counters(os.getpid())
    total=0
    for path in sorted(Path("weights/q4").glob("*.safetensors")):
        with path.open("rb") as f:
            size=path.stat().st_size
            header,=struct.unpack("<Q",f.read(8))
            assert 0<header<=size-8
            for name,info in json.loads(f.read(header)).items():
                if ".ple_embedding.ngram_embedding." not in name or not name.endswith(".weight"):continue
                a,b=info["data_offsets"]
                assert 0<=a<b<=size-header-8
                print("SPAN",path,name,info["dtype"],info["shape"],a,b)
                total+=b-a
                while load and a<b:
                    # Same range size as Qwen4PleTable::open, with a synchronous read.
                    chunk=os.pread(f.fileno(),min(b-a,64<<20),8+header+a)
                    assert chunk
                    a+=len(chunk)
    print("PAGEIN",load,total,"ms",(time.monotonic_ns()-start)*1e-6,"minor major bytes",*delta(before,counters(os.getpid())))
    assert total>0

warm(sys.argv[1]!="probe")
if sys.argv[1]!="probe":
    port,pid=sys.argv[1:]
    client="merge50/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py"
    before=counters(pid)
    subprocess.run([sys.executable,"-u",client,port,"single"],check=True)
    print("COUNTERS minor major bytes",*delta(before,counters(pid)))
