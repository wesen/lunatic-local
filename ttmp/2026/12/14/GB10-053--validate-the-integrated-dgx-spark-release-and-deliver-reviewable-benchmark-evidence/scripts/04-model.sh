#!/bin/bash
# Run one of the two failing Vulkan fixtures on the untouched upstream release,
# a private diagnostic copy, or the candidate. The shader compiler setup is from GB10-054.
set -euo pipefail
which=$1
source=$2
case "$which" in
    prefix)
        d=$(realpath ttmp/2026/12/14/GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/scripts)
        target=qwen4_q4km
        name=qwen4_multislot_branching_periodic_anchors_exact_retry_and_mtp_parity ;;
    inkling)
        d=$(realpath ttmp/2026/12/14/GB10-057--explain-the-inkling-vulkan-all-quantization-parity-failure-during-release-validation/scripts)
        target=all_models_23_quants
        name=inkling_all_23_quants_decode_batch_and_prefill_parity ;;
    *) exit 1 ;;
esac
sdk=$(realpath ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/.external/ci)
test -x "$sdk/usr/bin/glslc"
export PATH="$sdk/usr/bin:/home/manuel/.cargo/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$sdk/usr/lib/x86_64-linux-gnu"
date -u
origin=9ce565ee775e8e487afc2bd94ff631d555b9a2e9
case "$source" in
    upstream)
        dst=ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts/.external/upstream
        mkdir -p "$dst"
        if test ! -e "$dst/Cargo.lock";then git archive "$origin" Cargo.toml Cargo.lock README.md crates | tar -xf - -C "$dst";fi
        git archive "$origin" Cargo.toml Cargo.lock README.md crates | python3 -c '
import pathlib,sys,tarfile
root=pathlib.Path(sys.argv[1])
n=0
with tarfile.open(fileobj=sys.stdin.buffer,mode="r|") as archive:
    for item in archive:
        if item.isfile():
            assert archive.extractfile(item).read()==(root/item.name).read_bytes(),item.name
            n+=1
print("MATCH",n)
' "$dst"
        echo "SOURCE $origin"
        cd "$dst" ;;
    trace|tracefixed|coarse|stages|stagesfixed)
        dst="$d/.external/trace"
        mkdir -p "$dst"
        git archive f208b4c7c213278c2b93d44ab7a14eed83ced3b0 Cargo.toml Cargo.lock README.md crates | tar -xf - -C "$dst"
        if [[ $source == stagesfixed ]];then
            git archive ce1b6c391158bb3ff6869e4b23fefcdf42c1197d crates/vk/src/pipe.rs | tar -xf - -C "$dst"
        fi
        if [[ $source == tracefixed ]];then
            git archive b9400908278560c352a0470f38b26450b6fc4c0e Cargo.toml Cargo.lock README.md crates | tar -xf - -C "$dst"
        fi
        cd "$dst"
        sha256sum crates/vk/src/pipe.rs
        case "$source" in
            coarse) python3 "$d/02-stage.py" --coarse ;;
            stages*) python3 "$d/02-stage.py" ;;
            *) python3 "$d/01-trace.py" ;;
        esac ;;
    fixed|suite)
        git rev-parse HEAD
        git diff --check -- crates/model ;;
    *) exit 1 ;;
esac
sha256sum crates/model/tests/"$target".rs crates/model/src/{inkling*,qwen4_gpu}.rs
cargo +1.90.0 --version
if [[ $source == suite ]];then
    cargo +1.90.0 test --locked -p model --test "$target" -- --test-threads=1 --nocapture
else
    cargo +1.90.0 test --locked -p model --test "$target" "$name" -- --exact --test-threads=1 --nocapture
fi
date -u
