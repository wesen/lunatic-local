# The original Qwen4 verification policy

This is the first compiler experiment on the branch. It generates a Rust
function at development time. For runtime hooks, versioned modes, GPU code
generation and the workbench, start with the [user guide](README.md).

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

Edit the decision tree in [compile.mjs](compile.mjs) and run it without `--check` to regenerate
[generated.rs](../../crates/cuda/src/host/generated.rs) and [vectors.txt](../../crates/cuda/src/host/vectors.txt). A typed IR describes a closed
decision tree. The verifier starts with eight ready rows and refines this fact
on extension tests. Requested widths include the anchor. The existing host
bound can shorten a leaf to any positive smaller width.

The [finite model](calculus/model.ts) uses exact rationals and binary histories through four tokens.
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

## Comparing policies on one Spark

```sh
cargo build --release --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda
target/release/perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-policies --iters 128
```

The panel always uses the sampled configuration of the parity harness. Run
with a public benchmark prompt because the logs include model token IDs.
Each workload runs once through every arm for warmup, then forward and
reverse. The last two passes are timed including prefill. Reset clears prompt
checkpoints and attention rings but the draft shortlist persists. The harness
requires identical native and compiled schedules on measured passes.

The four fixed arms cap the requested width at 4, 8, 12 or 16, choosing the
largest supported value within that cap and the available rows. Adaptive arms
preserve the native extended-width choices. For the four/eight decision,
`confidence` sums the probabilities of reaching draft positions four through
seven. Its cutoff comes from GB10-041. `distinct` and `groups` divide that
score by predicted relative incremental expert work. Only the eight token IDs
and confidence from the previous draft are required. The latter three policy
names also work with `--qualify-rounds --round-policy`.

The fitted parameters in [routes.json](routes.json) come from
[DC-003's fitting script](../../ttmp/2026/12/19/DC-003--measure-adaptive-verification-and-expert-costs-on-spark/scripts/00-fit.py)
and GB10-028 on the historical Tulip branch. The
[report script](../../ttmp/2026/12/19/DC-003--measure-adaptive-verification-and-expert-costs-on-spark/scripts/02-report.py) validates
token parity and computes rates, callback gaps and host control times. CPU
control time includes proposal inspection, suffix extension and the policy.
Device confidence generation contributes to wall time separately. These
policies are experimental. No server default is changed.
