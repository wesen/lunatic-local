#!/bin/bash
# Compile only the target+drafter part of the established harness to avoid tracing the reference run.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
base=$(realpath "$1/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts")
cp "$base/00-build.sh" "$here/00-harness.sh"
python3 - "$base/00-probe.rs" "$here/00-probe.rs" <<'PY'
from pathlib import Path
import sys
p,d=map(Path,sys.argv[1:])
s=p.read_text()
# Keep the same prompt order as the comparison. 2304 is the shortest 256-aligned
# budget with a complete 256-token window past 2048 on the 150-token prompt.
s=s[:s.index('            let spec=run(')]+'            run(&mut runner,"draft")?;\n            return Ok(());\n        }\n'
d.write_text(s)
PY
sha256sum "$base/00-probe.rs" "$here/00-probe.rs"
p="$1/crates/cuda/src/qwen4_runner.rs"
test -f "$1/.probe-root"; test ! -e "$p.28"
cp "$p" "$p.28"
trap 'mv "$p.28" "$p"; touch "$p"' EXIT
sha256sum "$p"
python3 - "$p" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
a="                self.slots[0].pos = new_pos;"
assert s.count(a)==1
p.write_text(s.replace(a,'                println!("VERIFY {emitted} {w} {produced} {new_pos} {short_ctx}");\n'+a))
PY
bash "$here/00-harness.sh" "$1" "$2"
