"""Instrument the fixture's own mapped sequence counters. No new GPU work is submitted."""
from pathlib import Path
import sys,hashlib
tp=Path("crates/cuda/src/tp.rs")
engine=Path("crates/cuda/src/engine.rs")
test=Path("crates/cuda/tests/pp_qwen4_parity.rs")
s=tp.read_text()
i=s.index("pub struct PpLink {")
head,s=s[:i],s[i:]
for name in ["ready","free","dma_ready","dma_free"]:
    key=f"    _{name}: HostMappedBuffer,"
    assert s.count(key)==(1 if name.startswith("dma") else 2)
    s=s.replace(key,f"    _{name}: Arc<HostMappedBuffer>,")
    s=s.replace(f"_{name}: {name},",f"_{name}: Arc::new({name}),")
tp.write_text(head+s+'''
// Snapshots are diagnostic samples. Only read the flag arrays already allocated on coherent host memory.
pub(crate) fn observe_test_links(links:&[PpLink],ple:&PpPleComm){
    let links:Vec<_>=links.iter().map(|p|(
        p._ready.clone(),p._free.clone(),p._dma_ready.clone(),p._dma_free.clone(),
        p.producer.dma_host_seq.clone(),p.consumer.dma_host_seq.clone())).collect();
    let flags=(ple._ready.clone(),ple._free.clone());
    std::thread::spawn(move||{
        let start=Instant::now();
        let read=|x:&HostMappedBuffer,i:usize|{
            assert!((i*16+1)*8<=x.len());
            unsafe{std::ptr::read_volatile((x.host_ptr() as *const u64).add(i*16))}
        };
        let pair=|x:&HostMappedBuffer| [read(x,0),read(x,1)];
        let mut prev=String::new();
        loop{
            let ready:Vec<_>=(0..4).map(|r|[read(&flags.0,r),read(&flags.0,16+r)]).collect();
            let mut sample=format!("ready={ready:?} free={:?}",[read(&flags.1,0),read(&flags.1,2)]);
            for (i,(a,b,c,d,hp,hc)) in links.iter().enumerate(){
                let order=std::sync::atomic::Ordering::Relaxed;
                sample.push_str(&format!(" L{i} {:?}/{:?} dma {:?}/{:?} issued={}/{}",pair(a),pair(b),pair(c),pair(d),hp.load(order),hc.load(order)));
            }
            if sample!=prev {
                eprintln!("FLAGS t={:0.4} {sample}",start.elapsed().as_secs_f64());
                prev=sample;
            }
            // Sample 20 times per second during the bounded timing diagnostic.
            std::thread::sleep(std::time::Duration::from_millis(50));
        }
    });
}
''')
s=engine.read_text()
pivot="        let pp_stages = bundle.pp_stages;"
assert s.count(pivot)==1
engine.write_text(s.replace(pivot,pivot+'''
        if pp_stages==4 && bundle.tp_size==1{
            if let Some(ref ple)=bundle.pp_ple_comm{
                crate::tp::observe_test_links(&bundle.pp_links,ple);
            }
        }'''))
marks=Path(__file__).with_name("00-trace.py").read_text()
exec(marks[:marks.index("s=engine.read_text()")])
if sys.argv[1:] == ["--kernel"]:
    text=test.read_text()
    orig='std::env::set_var("LUNATIC_PP_DMA_MIN_ELEMS", "16384");'
    assert text.count(orig)==1
    # One more element than the largest 48-token activation forces the mapped copy kernel.
    test.write_text(text.replace(orig,orig.replace("16384",str(48*2560*4+1))))
else:
    assert not sys.argv[1:]
for p in (tp,engine,test):print("INSTRUMENT",p,hashlib.sha256(p.read_bytes()).hexdigest())
