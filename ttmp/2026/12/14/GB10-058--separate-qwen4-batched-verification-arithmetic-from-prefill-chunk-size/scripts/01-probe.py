"""Share the GB10-043 projection controls. Add the measured HC storage and an argument for replay."""
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
def once(a,b):
    global s
    assert s.count(a)==1, a
    s=s.replace(a,b)
once("let force_last = step%3==2;",'let force_last = step%3==2 && std::env::args().any(|s| s=="--pin-last");')
once('        println!("ALLOC ','''        println!("HC {} {} {} {}", self.n_slots,self.chunk,s.hc_lo_inj.len(),self.cfg.hc_lowrank+self.cfg.hc_count);
        println!("ALLOC ''')
p.write_text(s)
