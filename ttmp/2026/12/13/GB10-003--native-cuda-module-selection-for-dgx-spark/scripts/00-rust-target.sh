#!/bin/bash
# rustc probe without a driver or Cargo dependencies
set -eu
rustc --version
rustc --print cfg | grep -E 'target_(arch|os)'
GB10_PROBE=sm_121a rustc --edition=2021 --emit=metadata -o - - >/dev/null <<'RS'
const _: () = assert!(option_env!("GB10_PROBE").is_some());
const _: () = assert!(cfg!(target_arch = "x86_64") || cfg!(target_arch = "aarch64"));
fn main() {}
RS
echo 'compile-time target and explicit option available'
