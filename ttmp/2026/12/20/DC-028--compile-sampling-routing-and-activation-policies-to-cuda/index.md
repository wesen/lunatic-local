---
Title: Compile sampling routing and activation policies to CUDA
Ticket: DC-028
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Specialize sampling, constrained decoding, expert ranking and activation edits without changing their defined semantics or access policy.
LastUpdated: 2026-12-20T19:53:16.231273101-05:00
WhatFor: Build on DC-026, measure with DC-025 and use DC-027 for diagnostics.
WhenToUse: Use before adding a generated policy at any of the three model sites.
---

# Compile sampling routing and activation policies to CUDA

Specialize sampling, constrained decoding, expert ranking and activation edits without changing their defined semantics or access policy. Build on DC-026, measure with DC-025 and use DC-027 for diagnostics.

## Start here

[Compiling inference policies into specialized CUDA kernels](design-doc/01-compiling-inference-policies-into-specialized-cuda-kernels.md) is the intern guide. The implementation and hardware qualification are complete. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

Moving a bias before the map changed the lower-ID greedy winner in one of 16 exactly representable pairs. The width-four grammar mask alone uses 124,160 bytes at this vocabulary size. Logical bytes in the script do not measure physical traffic. The initial design experiment preceded the generated sampler tests below.

Reproduce the [experiment](scripts/01-order-and-cost.py) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-028*/scripts)
python3 "$s/01-order-and-cost.py"
```

## Implementation and decision

An explicit `s.fuse()` at the start of `before_sample` opts into the generated sampler. The interpreter still prepares dynamic row inputs. For constant handlers the compiler embeds the specified parameters and ordered edits. Grammar requests with the same opt-in render masks on the device using a shared host prefix walk. `r.rank_scale(id,gain)` permits an attenuated selection score at all Qwen4 routing sites. Authorized activation operations use native template specializations. See [the operator reference](../../../../../tools/decoding-compiler/PROGRAMS.md) and [qualification fixtures](scripts/04-panel.inference).

All five [device tests](scripts/retest.log) passed. The [mask probe](scripts/mask.log) matched all 147 projections. [The live study](scripts/08-results.txt) compared 64 calls per execution path, with a separate seven-call composition test on each path. Greedy graph HTTP throughput fell from 136.093 to 133.279 tokens/s. Selection and timing use the same coding prompt. The generated variant remains opt-in.

### Replay

From the repository root, check the [activation series](scripts/activations.log), live calls, and composition data without a GPU.

```sh
s=$(echo ttmp/2026/12/20/DC-028*/scripts)
node tools/decoding-compiler/inference.mjs "$s/04-panel.inference" | cmp - "$s/05-panel.json"
python3 "$s/07-compare.py" | diff - "$s/08-results.txt"
```

For a new acquisition use an isolated Spark checkout with the same target and draft as DC-025, an idle GPU and free loopback port 18828. Use tmux. The fresh output folder keeps the measured data intact.

```sh
cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda --bin lunatic-local
cargo test --offline --locked --release -p cuda --features cuda --lib -- --ignored --nocapture --test-threads=1 policy_tests gb10_direct_capture_and_sampler gb10_policy_intervals
mkdir "$s/fresh"
target/release/perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-activations --iters 8 > "$s/fresh/activations.log"
for arm in graph direct; do
    python3 -B "$s/06-live.py" "$arm" > "$s/fresh/$arm.jsonl"
    python3 -B "$s/06-live.py" "$arm" --composition > "$s/fresh/compose-$arm.jsonl"
done
python3 "$s/07-compare.py" "$s/fresh"
```

The device tests and both live executables require CUDA. The compiler artifact and `tools/decoding-compiler/infer.py` must be present on the Spark. The existing process for the workbench is independent of the qualification server.

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)

## Published report

[Compiling sampling and model policies for Qwen4](https://github.com/go-go-golems/go-go-parc/blob/2ae639b7cf5c152bca006af4aa61454640fd338d/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-028%20-%20Compiling%20sampling%20and%20model%20policies%20for%20Qwen4.md) is the technical analysis in the go-go-parc vault.
