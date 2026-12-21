---
Title: Evaluate GPU resident speculative decoding across rounds
Ticket: DC-029
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Test whether keeping successive speculative rounds on the GPU can reduce exposed host time while preserving state, delivery and cancellation.
LastUpdated: 2026-12-20T19:47:09.705558869-05:00
WhatFor: Measure first with DC-025. Reuse DC-026 device state for a bounded experimental continuation.
WhenToUse: Use before changing the verification loop or its state ownership.
---

# Evaluate GPU resident speculative decoding across rounds

Test whether keeping successive speculative rounds on the GPU can reduce exposed host time while preserving state, delivery and cancellation. Measure first with DC-025. Reuse DC-026 device state for a bounded experimental continuation.

## Start here

[Executing bounded speculative rounds on the GPU](design-doc/01-executing-bounded-speculative-rounds-on-the-gpu.md) is the intern guide. The measured decision is to retain ordinary replay. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

Across 244 traced graphs, 120 pairs had 2,522,080 ns of potentially removable delay. Only 92 pairs shared a realized width. The fixed-work gain bound for the recorded pairing is 0.039664 percent. A fixed-width pair would have a new schedule. Remeasure the opportunity on that control before investing in production code.

Reproduce the [experiment](scripts/01-pair-bound.py) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-029*/scripts)
python3 "$s/01-pair-bound.py"
```

## Refreshed result on the held-out panel

The `--gap-prompts` option in `perf_qwen4_cuda` pairs native and width-four runs. All 546 generations agreed across corresponding graph, direct and profiled arms. The [counterfactual](scripts/04-bound.py) joins 3,815 actual GPU intervals, including setup and cancellation, to their requests. Of those, 2,524 were warmed verification graphs.

| Policy | Warm graphs | Pairs | Charged delay | Throughput ceiling |
|---|---:|---:|---:|---:|
| Native | 1,188 | 576 | 11.368960 ms | 0.038165% |
| Fixed four | 1,336 | 652 | 11.496032 ms | 0.036833% |

The largest per-case estimate even after charging every transition was 0.16006% of elapsed time. The documented 3% gain requires 2.91262%. This ends the investigation before a multi-round prototype. There is no change to delivery, state reuse or serving.

From the repository root, reproduce the [recorded result](scripts/trace/result.txt) without a GPU.

```sh
s=$(echo ttmp/2026/12/20/DC-029*/scripts)
python3 "$s/04-bound.py" "$s/trace" | diff - "$s/trace/result.txt"
```

For a fresh acquisition use an idle Spark with Nsight Systems and run these commands in tmux. The second argument to the script must match the DC-011 digest. The output directory is new for each series.

```sh
cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda
bash "$s/03-profile.sh" "$s/fresh" ../dc11-questions.jsonl ../q4 ../draft
```

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)

## Published report

[Measuring the value of two consecutive Qwen4 verification rounds](https://github.com/go-go-golems/go-go-parc/blob/1b747e21967b70a39d18923fb7921631b045da79/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-029%20-%20Measuring%20the%20value%20of%20two%20consecutive%20Qwen4%20verification%20rounds.md) is the technical analysis in the go-go-parc vault.
