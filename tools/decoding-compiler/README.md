# Qwen4 decoding compiler

Run these commands from the repository root with Node 22.18 or newer. The
compiler imports the submodule source directly. The engine builds the checked-in
Rust output with Cargo, without running Node.

```sh
git submodule update --init tools/compiler-toolkit
node tools/decoding-compiler/calculus/test.ts
TK_CHECKS=1 node tools/decoding-compiler/calculus/test.ts
node tools/decoding-compiler/compile.mjs --check --replay ttmp/2026/12/19/DC-001*/scripts/dc1-qual.log
cargo test --locked -p cuda --lib round_tests
```

Edit the decision tree in `compile.mjs` and run it without `--check` to regenerate
`crates/cuda/src/host/{generated.rs,vectors.txt}`. A typed IR describes a closed
decision tree. The verifier starts with eight ready rows and refines this fact
on extension tests. Requested widths include the anchor. The existing host
bound can shorten a leaf to any positive smaller width.

The finite model uses exact rationals and binary histories through four tokens.
Generation checks each visible binary proposal prefix for those widths, including
the no-draft bonus step. The fixedDraw lowering is valid only for a known
candidate sampled against a fresh target draw. The finite checker compares
transition kernels including match flags. It does not model CUDA numerics,
seed trajectories or asynchronous state.

The Rust runner supplies the actual number of ready rows and consumes the plan
in one existing DFlash graph or direct launch. On a single-slot GB10 use
`perf_qwen4_cuda --model DIR --draft DIR --ctx 4096 --chunk 512 --qualify-rounds`
with `--round-policy observe` to check choices before dispatch, then
`--round-policy compiled` to select the generated result. The forced first
blocks bypass the width policy deliberately. Unforced continuations and
checkpoint replays select normally. Server requests retain the native policy.

The finite calculus and the initial policy are adapted from the December 19
*Compiling the Decoding Round* companion archive (calculus/ and lunatic/policy/).
The original width expression comes from LunaRoute's Qwen4Cuda runner at
e3c9f6a. The fixedDraw rewrite, backend qualification, trace replay and local
submodule integration are part of this experiment.
