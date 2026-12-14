#!/bin/bash
# Use the scratch tree built by 12-rows.sh. No other workload may use this checkout.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
san=/usr/local/cuda/bin/compute-sanitizer
"$san" --version
file=crates/cuda/src/runner.rs
sha256sum "$file"
test ! -e "$file.save004"
cp "$file" "$file.save004"
trap 'mv "$file.save004" "$file"' EXIT
sed -i 's/let per_row = self.sm == Sm::Sm121a/let per_row = false \&\& self.sm == Sm::Sm121a/' "$file"
grep 'let per_row = false' "$file"
# The shorter toy fixture may be insensitive. Record its actual outcome.
if "$cargo" test --locked -p cuda --features cuda --lib gb10_gqa3 -- --test-threads=1 --nocapture; then
    echo "shared origin was indistinguishable on this small fixture"
else
    echo "shared origin failed the small fixture"
fi
mv "$file.save004" "$file"
trap - EXIT
touch "$file"
sha256sum "$file"
"$cargo" test --locked -p cuda --features cuda --lib gb10_gqa3 --no-run --message-format=json >.gb4-tests.json
bin=$(python3 - <<'PY'
import json
out=[]
for line in open(".gb4-tests.json"):
    x=json.loads(line)
    if x.get("executable") and x["target"]["name"]=="cuda":
        out.append(x["executable"])
assert len(out)==1, out
print(out[0])
PY
)
sha256sum "$bin"
for tool in memcheck synccheck; do
    "$san" --tool "$tool" --error-exitcode 1 "$bin" gb10_gqa3 --test-threads=1 --nocapture
done
date -u
