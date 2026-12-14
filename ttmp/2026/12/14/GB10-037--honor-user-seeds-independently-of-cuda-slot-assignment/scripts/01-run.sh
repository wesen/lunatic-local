#!/bin/bash
# The original and corrected binaries log only the prompt length, admission order, slot and seed.
set -euo pipefail
tree=$1
here=$(realpath "$(dirname "$0")")
test -f "$tree/.probe-root"
p="$tree/crates/serve/src/lib.rs"
test ! -e "$p.37"
echo "48795e18f17bd99fbf799f6a024a8bd597c30e7f06e24dd588be7eacaea39b30  $p.37base" | sha256sum -c -
cp "$p" "$p.37"
trap 'mv "$p.37" "$p"; touch "$p"' EXIT
shared="$tree/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts"
sha256sum "$shared"/{07-stream.py,08-serve.sh} "$p.37" "$p.37base"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
( cd "$tree"; "$cargo" test --locked -p serve --no-default-features --features cuda --lib cuda_request_keeps -- --nocapture )
for arm in before after;do
    if test "$arm" = before;then cp "$p.37base" "$p";else cp "$p.37" "$p";fi
    python3 - "$p" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
mark="                        let prefill_res = {"
assert s.count(mark)==1
p.write_text(s.replace(mark,"""                        for (idx, ((slot, r), cs)) in to_admit.iter().zip(&admit_samples).enumerate() {
                            if let (Some((_, client)), Some((_, active))) = (r.sample.as_ref(), cs) {
                                eprintln!("ADMIT {} {idx} {slot} {} {client} {active}",to_admit.len(),r.ids.len());
                            }
                        }
"""+mark))
PY
    sha256sum "$p"
    ( cd "$tree"; "$cargo" build --locked -p lunatic-local --no-default-features --features cuda --bin lunatic-local )
    for family in q4 ink;do
        echo "ARM $arm $family"
        bash "$shared/08-serve.sh" "$tree/target/debug" "$family" plain 8192 2 --client "$here/01-seeds.py" "$shared/07-stream.py"
        echo "ENDARM $arm $family"
    done
done
date -u
