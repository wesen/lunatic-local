---
Title: Evaluating adaptive speculation and expert cost
Ticket: DC-011
Status: active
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
Summary: "Test whether programmable lookahead and expert-aware selection improve committed throughput over the native governor on unseen requests. Separate E2 policy cost from E3 route information."
LastUpdated: 2026-12-19T22:28:09.094981942-05:00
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
