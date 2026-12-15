"""Select the existing single-device variant of the v0.4.8 benchmark Runner for a direct-worker probe."""
from pathlib import Path
import sys
source=Path(sys.argv[1])
s=source.read_text()
needle='        if verify_parity {\n'
assert s.count(needle)==1 and 'Runner::Tp1' not in s
s=s.replace(needle,needle+'            let Runner::Tp1(mut runner) = runner else { anyhow::bail!("probe requires --tp 1"); };\n')
Path(sys.argv[2]).write_text(s)
