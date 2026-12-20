---
Title: Evaluating adaptive speculation and expert cost
Ticket: DC-011
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Existing experiment panel
    - Path: repo://crates/cuda/src/host.rs
      Note: Native and expert predictions
    - Path: repo://tools/decoding-compiler/programs/confidence.ts
      Note: Loaded confidence selector
    - Path: repo://ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/01-panel.py
      Note: Pinned Spec-Bench smoke test
ExternalSources: []
Summary: Test whether programmable lookahead and expert-aware selection improve committed throughput over the native governor on unseen requests. Separate E2 policy cost from E3 route information.
LastUpdated: 2026-12-20T00:09:57.682460571-05:00
WhatFor: ""
WhenToUse: ""
---

# Evaluating adaptive speculation and expert cost

Test whether programmable lookahead and expert-aware selection improve committed throughput over the native governor on unseen requests. Separate E2 policy cost from E3 route information.

## What this experiment can establish

The archive's §§4.4 and 6.3–6.6 compare adaptive plans for a fixed target. Our first domain is single-slot Qwen4 DFlash2 on GB10, with a declared sampler, numerical path, output limit, prompt reuse policy and legal widths. Only actions qualified under DC-013 enter the equivalence comparison. Changing expert rankings changes the target and belongs in a separate intervention trial. The simplest performance baseline is the native governor. Ordinary generation measures the value of speculation itself. Use both because they answer different questions.

## Pilot on December 19

The [pinned Spec-Bench data](https://raw.githubusercontent.com/hemingkx/Spec-Bench/fd2c1cd7d2201ef71db4c5f4e455008f017967bf/data/spec_bench/question.jsonl) contains 480 records. This exercise used one first turn from each of the 13 raw category labels, including eight MT-Bench subcategories. These items are now development data. The [upstream benchmark](https://github.com/hemingkx/Spec-Bench) has different models, templates and measurement rules. This is a workload transfer to the Spark. It does not reproduce a leaderboard score.

The first panel repeated each arm in forward and reverse order after warming all arms. This failed to equalize cache state. Full prefix hits occurred on 13 of 26 stock DFlash requests and all 26 loaded baseline requests. The apparent 10.29% gain is unusable for attribution. The second panel primed each measurement with the same request under the same policy. Every measured request then reported a full prompt hit.

| Primed arm | HTTP completion tokens/s | Relative to stock DFlash |
| --- | ---: | ---: |
| Ordinary | 61.019 | −42.10% |
| Stock DFlash | 105.394 | reference |
| Loaded baseline with events | 105.387 | −0.01% |
| Request eight rows | 101.853 | −3.36% |
| Confidence | 109.056 | +3.47% |
| Predicted expert groups | 109.196 | +3.61% |

The six arms each delivered 1,456 usage tokens over 26 measured calls. Each measured message digest, completion count and finish reason matched the corresponding ordinary request. Twelve of 26 decision histograms differed between confidence and group scoring. Their aggregate rates differed by 0.13% and their order reversed between passes. This gives no reason to prefer the more complex controller. The coding prompt benefited from confidence while the translation prompt slowed down. One example per category cannot characterize the category.

[Reproduction commands and scope](scripts/00-runbook.md) · [Initial panel](scripts/summary.txt) · [Primed panel](scripts/paired.txt)

## Which literature experiments to run

1. Establish ordinary, fixed legal widths, native adaptive, generated Rust and interpreter-loaded equivalent controls on the same workload. Compare emitted IDs and state, effective widths, acceptance, useful outputs per round and latency. Separate attached telemetry from selection-only cost. Retain this pilot's cache checks.
2. [Dynamic speculation lookahead](https://proceedings.mlr.press/v262/mamou24a.html) trains a continue-or-stop classifier after sequential draft tokens. Compare the [confidence-threshold heuristic](https://huggingface.co/blog/dynamic_speculation_lookahead) and the trained decision separately. A DFlash block is already produced when this engine chooses a verification width. Restricting a prefix saves verification work but cannot recover the initial block generation cost. Implement a sequential proposer with per-step features and the original training protocol for a direct replication. Label the block experiment an adaptation.
3. [EcoSpec](https://arxiv.org/html/2607.12696v1) assigns incremental expert cost when selecting tree candidates. The current group heuristic estimates prefix cost. Add a diagnostic producer at the DC-008 kernel boundary for per-launch labels. Fit matched width, batch, context and recent-acceptance predictors with and without route features. Compare absolute footprint, marginal previously unseen experts, eight-row groups, shuffled features within context and width, and actual future routes as an offline upper bound. Keep future labels invisible to the live controller. A direct replication needs the original draft-tree backend and model setup. Report it separately.
4. Add a dense control and separate hardware replication. Compare cold and warm prefixes, indexer boundaries, natural clamps, sequential requests and only E1-qualified batches. Include the deployment cost of feature generation, control, synchronization, state repair and publication.

## Decision protocol

Pin weights, tokenizer, quantization, driver, source and workload revisions. Record the named reference contract and first disagreement in DC-012. Freeze disjoint tuning and evaluation prompt families before fitting. Choose replication counts from between-prompt and between-run variation estimated in the pilot. Pair trials by prompt, seed and cache condition. Balance arm order, isolate timing hardware and report paired uncertainty by resampling complete prompt families. Keep errors and early stops visible, and count delivered useful outputs rather than all verification rows.

Separate post-prefill committed throughput from full HTTP rates and open-loop service latency. Measure callback p95 from timestamps. The proposal's provisional thresholds are under 1% equivalent-policy time cost and at least 5% held-out throughput improvement for E2, at least 3% extra gain from expert information for E3 and 3% over warmed graphs for E4. Limit p95 regression to 5% within each primary workload. These are research decision criteria from §6.1, not facts about GPU performance. Require the corresponding bound to clear the target, conditional on E1. No pilot meets that evidentiary standard.

**Later** — A quality-changing expert budget or score intervention needs a separate evaluation against an explicitly modified model.

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-evaluating-adaptive-speculation-and-expert-cost.md)

[Tasks](tasks.md) · [Diary](reference/01-diary.md) · [DC-009](../DC-009--stateful-programs-across-inference-hooks/index.md) · [DC-010](../DC-010--compiling-bounded-continuations-for-the-gpu/index.md) · [DC-012](../DC-012--live-inference-observatory-and-benchmark-replay/index.md) · [DC-013](../DC-013--round-contracts-and-differential-state-verification/index.md)

## E2 and E3 decision

Keep the native default. The [held-out report](scripts/04-held-out-results.md) covers 14 arms on the same 13 prompt families in both orders. All 364 measured ordinary and speculative requests agreed on IDs, text digests, completion counts and finish reasons. These observations leave the DC-013 fresh-prefill discrepancy unresolved. No policy passed a general state-equivalence gate.

- **E2**. The loaded equivalent reproduced native decisions with an upper paired time difference of +0.12% at 95% confidence. The best fitted controller gained 4.25% HTTP throughput with a paired interval of +0.95% to +8.17%. It missed the 5% target and one writing example exceeded the proposed 5% callback p95 regression limit. Minimum confidence is a block-width adaptation because all proposals already exist at the decision.
- **E3**. Including the last resolved expert footprint changed six schedules and reduced HTTP throughput by 1.52% versus the fitted control without expert data. The interval was −1.90% to −1.16%. A predictor allowed to read the actual marginal footprint in retrospective replay gained about 0.78% on that narrower metric. None establishes the required 3% gain.

[Protocol and reproduction](scripts/03-protocol.md) · [Input split](scripts/schedule.json) · [Paired uncertainty](scripts/report.json) · [Launch probes](scripts/probes.jsonl) · [Measured requests](scripts/evaluations.jsonl)

### Independent controls on the same GB10

The [raw panel](scripts/raw-greedy.jsonl) uses three built-in Qwen4 prompts, ten arms, one warm-up pass, and two measured orders. Each request resets the prompt cache. The elapsed interval starts at the first token callback and ends when generation returns. The numerator excludes the first token and any terminal stop ID. All 90 trials matched ordinary IDs. Native and generated plans chose identical widths in the two measured passes. Native gave 140.36 tokens/s, compiled 140.03, confidence 145.69, and the group heuristic 144.72. Different prompts, cache conditions and clocks preclude pooling these observations with HTTP measurements.

The [dense control](scripts/dense.jsonl) uses Qwen3.5-4B-Q4_K_M. For each held-out first turn, generate a greedy reference prefix once. After resetting and prefilling the identical input, call the existing dense verifier on the first two or four reference tokens. These are the endpoints of its supported width range. The timed interval includes GPU execution, synchronization and ID readout. There is no expert dispatch. All 104 outputs agreed with the corresponding serial continuation. In both measured orders, width four took longer in every one of 26 pairs. The median paired increment was 1.262 ms. The dense control establishes width cost independently of routing. Its model, width range and teacher-forced inputs differ from Qwen4, so subtraction cannot identify a Qwen4 routing cost.

Run from the Spark workspace using the same model paths, public question file, schedule and release binaries as the protocol. The dense target also needs its matching sidecar. Reuse the sidecar across runs.

```sh
./perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-policies --panel-greedy --iters 64 > panel.txt
grep '^TRIAL ' panel.txt | cut -c7- > raw-greedy.jsonl
cargo run --offline --locked --release -p cuda --features cuda --example dense_verify -- \
  ../dense/Qwen3.5-4B-Q4_K_M.gguf dc11-questions.jsonl schedule.json > dense-output.txt
grep '^{' dense-output.txt > dense.jsonl
python3 05-controls.py
```

The [reducer](scripts/05-controls.py) expects the two JSONL files and the frozen schedule beside it. [Recorded output](scripts/controls.txt) includes callback tails and host control cost. Independent hardware replication remains open. The pre-existing Qwen4 service stayed online during the trials. We made no requests to it and cannot rule out unrelated traffic.
