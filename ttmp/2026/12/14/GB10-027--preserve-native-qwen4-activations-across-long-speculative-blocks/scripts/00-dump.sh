#!/bin/bash
# Instrument the pre-penalty code at 71ef538. Use GB10-024's transient client.
set -euo pipefail
date -u
tree=$1
here=$(realpath "$(dirname "$0")")
base=$(realpath "$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts")
cd "$tree"
test -f .probe-root
p=crates/cuda/src/qwen4_runner.rs
sha256sum "$p" "$base/00-probe.rs" "$here/00-dump.rs"
test ! -e "$p.27"
cp "$p" "$p.27"
trap 'mv "$p.27" "$p"; touch "$p"' EXIT
python3 - "$p" "$here/00-dump.rs" <<'PY'
from pathlib import Path
import sys
p,mod=map(Path,sys.argv[1:])
s=p.read_text()
for a,b in [
 ('    pub fn generate_stream(',mod.read_text()+'\n    pub fn generate_stream('),
 ('                // Advance CPU `ple_prev`', '                self.dump_decision(emitted,produced,w)?;\n                // Advance CPU `ple_prev`'),
 ('            self.slots[0].pos += 1;', '            self.dump_decision(emitted,1,1)?;\n            self.slots[0].pos += 1;')]:
    assert s.count(a)==1,a
    s=s.replace(a,b)
p.write_text(s)
PY
(cd ..; bash "$base/00-build.sh" "$tree" states)
date -u
