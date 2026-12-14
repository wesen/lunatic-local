#!/bin/bash
# Isolate visit scheduling and geometry effects in the small model. Restore source afterwards.
set -euo pipefail
cd probe
src=crates/cuda/src/runner.rs
test -f .probe-root
cp "$src" runner-original.rs
trap 'cp runner-original.rs "$src"' EXIT
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
for config in loop no_loop no_loop_old loop_heads loop_rank loop_heads_rank; do
    echo "config=$config"
    cp runner-original.rs "$src"
    case "$config" in
        no_loop*) sed -i '/fn gb10_gqa3_verification_matches_single_step_taps/,$s/toy_inkling2_config(true, true)/toy_inkling2_config(false, true)/' "$src" ;;
        *heads*) sed -i '/cfg.text.num_attention_heads = 3/i\    cfg.text.num_key_value_heads = 8; cfg.text.swa_num_key_value_heads = 8;' "$src" ;;
    esac
    case "$config" in
        *old) sed -i 's/|| (self.sm == Sm::Sm121a && save_verify_conv)//' "$src" ;;
        *rank) sed -i '/cfg.text.num_attention_heads = 3/i\    cfg.text.loop_config.as_mut().unwrap().gate_rank = 64;' "$src" ;;
    esac
    sha256sum "$src"
    /home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib gb10_gqa3 -- --test-threads=1 --nocapture || echo "test failed for $config"
done
