#!/bin/bash
# Fixed history release timing with only 6771267's CUDA changes removed or restored.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
dir=$d/.external/time
s45=$(realpath "$d"/../../GB10-045--*/scripts)
s49=$(realpath "$d"/../../GB10-049--*/scripts)
tree=$(realpath "$1")
date -u
test "$(cat "$tree/.probe-root")" = a0dbbdd6f0061c045f9555ecb294914c672c7e68
if test "$2" = build;then
    mkdir -p "$dir"
    # Generate exactly the same token arrays and compile the same graph timing loop as P07.
    sed -n '/^python3 - /,/^PY$/p' "$s49/02-build.sh" >"$dir/ids.sh"
    here=$s49 stage=$dir bash "$dir/ids.sh"
    cp "$s49/05-clock.rs" "$dir/01-forced.rs"
    sed -e '/^export CARGO_PROFILE_DEV/d' -e 's/cargo build --locked/cargo build --release --locked/' \
        -e 's,target/debug/,target/release/,' "$s45/01-build.sh" >"$dir/01-build.sh"
    gzip -dc "$d/07-before.patch.gz" >"$dir/before.patch"
    echo "1d1dad2b2ed391083cdd03d42dab1c8f0926a535ef26e80ba9a77aaae63d290c  $dir/before.patch"|sha256sum -c -
    cd "$tree"
    git apply --check "$dir/before.patch"
    files=(crates/cuda/cu/inkling2_attn.cu crates/cuda/cu/inkling2_common.cuh crates/cuda/cu/inkling2_norm_res.cu)
    sha256sum "${files[@]}" >"$dir/post.sha"
    for arm in original clipped;do
        if test "$arm" = original;then
            git apply "$dir/before.patch"
            trap 'git apply -R "$dir/before.patch"' EXIT
        else
            git apply -R "$dir/before.patch"
            trap - EXIT
            sha256sum -c "$dir/post.sha"
        fi
        echo "BUILD $arm"
        sha256sum "${files[@]}"
        time bash "$dir/01-build.sh" "$tree"
        cp target/release/perf_inkling "$dir/$arm"
    done
else
    test "$(cat gb48-costbuild.rc)" = 0
    sha256sum "$dir"/{original,clipped,01-forced.rs,00-ids.rs}
    export INK_NO_PREFIX_CACHE=1
    # ABBA and BAAB balance order and linear drift within each block.
    for arm in original clipped clipped original clipped original original clipped;do
        echo "TRIAL $arm"
        date -u
        nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
        "$dir/$arm" --model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 \
            --tp 1 --verify-parity --no-draft --factors 15
    done
fi
date -u
