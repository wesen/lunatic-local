#!/usr/bin/env python3
"""Visit both supported widths, preserving the launch, acceptance and commit code."""
from pathlib import Path
import sys

def with_extension(s):
    i=s.index("        let mut ext16_hits = 0usize;")
    j=s.index("        let w = if b <= ",i)
    return s[:i]+'''        // Exercise W=16 on the second call of each triplet. Copy eight real
        // candidate IDs to the second half, independent of prompt repetition.
        static STEP: std::sync::atomic::AtomicUsize=std::sync::atomic::AtomicUsize::new(0);
        let step=STEP.fetch_add(1,std::sync::atomic::Ordering::Relaxed);
        let ext16_hits=if step%3==1 {
            assert!(max_p+16<=self.cfg.indexer_budget);
            for block in &mut blocks { block.copy_within(0..8,8); }
            b
        } else {0};
'''+s[j:]

if __name__=="__main__":
    d=Path(__file__).resolve().parent
    p=Path(sys.argv[1])
    p.write_text(with_extension(p.read_text())+(d/"02-measure.rs").read_text())
