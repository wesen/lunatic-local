#!/usr/bin/env python3
"""Replace only the last block's proposals, on the host and in the mapped GPU input."""
from pathlib import Path
import sys
p=Path(sys.argv[1])
src=p.read_text()
start=src.index("        let step=STEP.fetch_add(")
end=src.index("        let w = if b <= ",start)
src=src[:end]+'''        let force_last = step%3==2;
        if force_last {
            for block in &mut blocks {
                assert_eq!(block[0],550);
                block[1..8].copy_from_slice(&[29806,271,71093,12305,198,1445,14856]);
            }
        }
'''+src[end:]
i=src.index("        if w > 8 {",end)
src=src[:i]+src[i:].replace("        if w > 8 {","        if force_last || w > 8 {",1)
p.write_text(src)
