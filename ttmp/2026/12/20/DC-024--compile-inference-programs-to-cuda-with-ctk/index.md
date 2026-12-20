---
Title: Compile inference programs to CUDA with CTK
Ticket: DC-024
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Compile bounded per-logit expressions to CUDA on demand and reuse them safely across pinned Qwen4 inference modes.
LastUpdated: 2026-12-20T16:33:47.779589776-05:00
WhatFor: Deliver the first CTK device backend and assess its correctness, residency and runtime cost.
WhenToUse: Read before adding device-side inference hooks or modifying graph selection for generated code.
---

# Compile inference programs to CUDA with CTK

The engine now compiles a bounded `transform_logit` handler for single-slot Qwen4 CUDA. [Run it through the operator client](../../../../../tools/decoding-compiler/INFERENCE.md#compiling-a-logit-transform-to-cuda). The GB10 trial established direct and graph agreement. The scale-only trial showed no measurable speedup.

## Start here

[Read the project report in go-go-parc](https://github.com/go-go-golems/go-go-parc/blob/68e2e5f4bc78ceac26ee4a3186a888eca090fc62/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-024%20-%20Compiling%20inference%20programs%20to%20CUDA%20with%20CTK.md). It explains the implemented source and device contracts, graph and module ownership, live retirement experiment and timing results.

Read [From CTK to GPU code for Qwen4 inference](design-doc/01-from-ctk-to-gpu-code-for-qwen4-inference.md). It follows a score transform through the current host compiler, the proposed device IR, CUDA compilation, the sampler, the mode cache and the workbench. It includes the source syntax, wire example, ABI, API calls and test plan.

- [Implementation tasks](tasks.md) track four engineering milestones.
- [Diary](reference/01-diary.md) records the source revision, commands, limitations and delivery.
- [Change history](changelog.md) records the ticket milestones.
- [Review notes](various/01-guide-review.txt) identify first-draft questions addressed in the guide.

## Evidence

[01-lower.mjs](scripts/01-lower.mjs) builds two CTK expressions with the pinned toolkit. [02-spark.py](scripts/02-spark.py) generates CUDA for those fixed examples and uses NVRTC to compile and launch the maps. The [GB10 receipt](scripts/03-spark.jsonl) records two compilations and three launches. All 1,542 score comparisons matched. The repeated A reused the previously loaded function. This establishes isolated compilation and execution. The experiment did not use model weights or CUDA graph replay.

The **integrated run** uses the production engine. [Device measurements and source](scripts/08-device.txt) include 198,144 bitwise comparisons and timings for 248,320 columns. [Graph](scripts/graph.jsonl) and [direct](scripts/direct.jsonl) receipts contain 73 completions each and one deliberate disconnect per process. All 73 paired traces matched. A warmed unclamped factor of 0.5 delivered 162.26 tokens/s versus 162.25 for the unchanged programmed control on the graph run. The clamped Half example changed the output to repeated zero IDs and delivered 116.02 tokens/s.

## Reproduce the checks

Run `python3 ttmp/2026/12/20/DC-024--compile-inference-programs-to-cuda-with-ctk/scripts/07-compare.py` from the checkout root for the archived comparison. Each row holds a synthetic prompt's token IDs, receipt timestamps, round tuples in position, width, matched, delivered order, usage and operator execution fields. Event times are client observations. The start of a verification round can precede its first delivered token by many milliseconds.

For a new run on the same Spark layout, use a separate checkout so that the archived receipts stay available. The launcher requires the target in `../q4`, the DFlash2 weights in `../draft` and a free loopback port 18824. It creates a private temporary access file and stops only the server it launched. The device log includes compiler output from the Rust tests. Record the host and model versions alongside it.

```sh
s=ttmp/2026/12/20/DC-024--compile-inference-programs-to-cuda-with-ctk/scripts
node tools/decoding-compiler/inference.mjs "$s/04-live.inference" > "$s/05-live.json"
cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local
cargo test --offline --locked --release -p cuda --features cuda --lib logit_jit -- --include-ignored --nocapture --test-threads=1 > "$s/08-device.txt" 2>&1
python3 -B "$s/06-live.py" graph > "$s/graph.jsonl"
python3 -B "$s/06-live.py" direct > "$s/direct.jsonl"
python3 "$s/07-compare.py"
```

The analysis assumes this model, prompt template, cache hits and width menu. It fails when the expected comparison no longer holds. The logit map is model-independent arithmetic, but the exact output sequences and the cost measurements belong to this fixture.

## Completion criteria

An operator can deploy two checked score maps, warm them, switch between pinned revisions and inspect their execution. The generated pass must cover first, ordinary and speculative target draws, preserve downstream masking and sampling, and keep code alive through graph retirement. Compare the exact score fixtures and measure setup, warm cost and switching independently.

DC-007 supplies sampling semantics, DC-010 measures the opportunity for device control and DC-013 documents the limits of cross-shape comparisons. DC-017 through DC-020 supply the catalog, API, typed language and graph reuse. DC-022 and DC-023 supply the workbench.
