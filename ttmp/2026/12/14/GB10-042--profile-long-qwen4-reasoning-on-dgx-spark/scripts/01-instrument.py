#!/usr/bin/env python3
"""Add a buffered CPU timeline to the direct test copy of Qwen4Cuda::generate_stream."""
from pathlib import Path
import sys

def replace(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)

def instrument(s):
    start=s.index("    pub fn generate_stream(")
    end=s.index("        // Plain decode also completes",start)
    x=s[start:end]
    x=replace(x,"            let t_dec = std::time::Instant::now();", '''            // Diagnostic only. Allocation and formatted output are outside the clock.
            let want_trace = std::env::args().any(|s| s == "--profile-tail") && max_new > 2048;
            let mut capture = None;
            let mut timeline = Vec::with_capacity(max_new);
            let t_dec = std::time::Instant::now();''')
    x=replace(x,"                self.run_df2_round(w, short_ctx, head)?;",'''                if want_trace && capture.is_none() && emitted >= max_new - 2048 {
                    crate::runtime::check(unsafe { cudarc::driver::sys::cuProfilerStart() }, "cuProfilerStart")?;
                    capture = Some(timeline.len());
                }
                self.run_df2_round(w, short_ctx, head)?;''')
    x=replace(x,"                widths[w - 1] += 1;",'''                widths[w - 1] += 1;
                timeline.push((emitted, w, produced, new_pos, short_ctx, periodic,
                               t_dec.elapsed().as_nanos() as u64));''')
    x=replace(x,"            stats.verify_secs = t_dec.elapsed().as_secs_f64();",'''            stats.verify_secs = t_dec.elapsed().as_secs_f64();
            if capture.is_some() {
                crate::runtime::check(unsafe { cudarc::driver::sys::cuProfilerStop() }, "cuProfilerStop")?;
            }
            println!("WINDOW {} {} {} {}", prompt.len(), emitted, max_new, capture.unwrap_or(timeline.len()));
            for &(count, w, prod, pos, dense, periodic, ns) in &timeline {
                println!("ROUND {count} {w} {prod} {pos} {dense} {periodic} {ns}");
            }
            if let Some(first) = capture {
                let (mut acc,mut drafted) = (0,0);
                for &(count, w, prod, pos, dense, _, _) in &timeline[first..] {
                    println!("VERIFY {count} {w} {prod} {pos} {dense}");
                    acc += prod - 1;
                    drafted += w - 1;
                }
                println!("METRIC draft late {} 0 rounds={} accepted={} drafted={}",
                    emitted - timeline[first].0, timeline.len() - first, acc, drafted);
            }''')
    return s[:start]+x+s[end:]

if __name__=="__main__":
    p=Path(sys.argv[1])
    p.write_text(instrument(p.read_text()))
