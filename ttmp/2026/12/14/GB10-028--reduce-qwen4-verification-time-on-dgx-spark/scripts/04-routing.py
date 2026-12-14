#!/usr/bin/env python3
"""Diagnostic overload for Qwen4Scratch, restored by 04-routes.sh. Prefixes encode only public test inputs."""
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
def replace(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)

replace('    moe_ids: DeviceBuffer,', '    route_trace: DeviceBuffer,\n    moe_ids: DeviceBuffer,')
replace('            moe_ids: DeviceBuffer::alloc', '            route_trace: { let b = DeviceBuffer::alloc(&ctx, 40 * 129 * 4)?; b.zero()?; b },\n            moe_ids: DeviceBuffer::alloc')
needle='            self.launch_moe_and_shexp(lw, m, mxfp8_sc)?;'
replace(needle,needle+'''
            if spec_verify && !batched {
                assert!(m <= 16 && l < 40);
                let dst = self.scratch.route_trace.ptr() + (l*129*4) as u64;
                crate::runtime::copy_dtod_async(dst, self.scratch.moe_offsets.ptr()+(256+16)*4,4,&self.stream)?;
                crate::runtime::copy_dtod_async(dst+4, self.scratch.moe_ids.ptr(),m*8*4,&self.stream)?;
            }
''')
needle='                self.slots[0].pos = new_pos;'
replace(needle,'''                let mut route = vec![0u32;40*129];
                self.scratch.route_trace.read(0,bytemuck::cast_slice_mut(&mut route))?;
                let mut file=std::fs::OpenOptions::new().create(true).append(true).open(flag_route())?;
                std::io::Write::write_all(&mut file,bytemuck::cast_slice(&route))?;
                println!("TRACE {emitted} {w} {produced} {new_pos} {short_ctx} {ext_w} {:?} {:?}",&block[..w],&out_toks[..produced]);
'''+needle)
s+='\nfn flag_route() -> String { let args=std::env::args().collect::<Vec<_>>(); args[args.iter().position(|s|s=="--routes").unwrap()+1].clone() }\n'
p.write_text(s)
