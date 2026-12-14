---
Title: Profile native GB10 Qwen4 verification and select an optimization from measured costs
Ticket: GB10-028
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Causal draft attention timing
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Verification and expert dispatch
    - Path: repo://ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/04-analyze.py
      Note: Match descriptors to timed widths
ExternalSources: []
Summary: Find which operations dominate a verified native Qwen4 round before changing the kernel schedule.
LastUpdated: 2026-12-14T00:17:11.263725751-05:00
WhatFor: ""
WhenToUse: ""
---

# Measuring the cost of verified Qwen4 tokens on DGX Spark

> [!summary]
> The most expensive kernels in a speculative decoder can differ from the kernels that offer the largest attainable gain. On one DGX Spark, the routed experts in a long Qwen4 round account for 19.82 ms. A simple streaming calculation explains 17.55 ms of that time. The smaller 6.23 ms spent in draft attention admits a much larger reduction. After that reduction, the measured cost per useful token favors improving the draft.

## Define the unit of computation

A language model consumes a prefix of token IDs and assigns scores to the possible next IDs. In the simplest decoding loop the engine evaluates the large model once per generated token. A speculative engine uses a smaller model to propose several tokens. It then evaluates the large model on those proposed positions in parallel. Prediction quality determines how much of that parallel work contributes to the response.

This article concerns a native Qwen4-35B-A3B model with a DFlash2 drafter, a single active request and one GB10. The primary input is the public [NInfer structured JSONL case](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md). Code, prose, short arithmetic and interruption probes expose behavior with less repetition. The target uses the same numerical policy as the ordinary CUDA decoder. The tests use both greedy and seeded selection. [[PROJECT REPORT - GB10-020 - Preserving the native Qwen4 target during speculative verification on DGX Spark|The earlier parity study]] explains why the numerical policy matters.

Let $w$ denote the number of rows in a verification call. The first row consumes an already known token, the anchor. The other $w-1$ rows consume proposed tokens. Each row produces one distribution. Starting from the first distribution, the verifier selects the target token for the current history. If it agrees with the corresponding proposal, the next distribution is valid. If it differs, the verifier emits the target token and ends the round. Complete agreement permits one final target token.

```mermaid
flowchart TD
    A[Committed prefix and anchor] --> B[DFlash2 proposes seven positions]
    B --> C[Select verification width and optional history extension]
    C --> D[Evaluate target rows]
    D --> E[Compare each proposal with target selection in order]
    E --> F[Commit matching prefix and one target token]
    F --> G[Advance valid cache positions]
    G --> H{At end of response?}
    H -->|No| B
    H -->|Yes| I[Return delivered IDs]
```

Write $a_i$ for the accepted proposals in round $i$ and $b_i$ for the number of tokens that reach the caller. Usually $b_i=a_i+1$. A stop condition or a generation cap may truncate the last round. The first token of the response comes from prefill. For a response of $N$ delivered tokens the decode work covers $N-1=\sum_i b_i$.

The useful throughput over the sequence is

$$
R = \frac{\sum_i b_i}{\sum_i t_i}.
$$

Here $t_i$ includes the work needed to advance from one round to the next. Reporting the arithmetic mean of individual $b_i/t_i$ weights short and long intervals equally. It gives a different quantity. A second potential error is using the number of candidates processed by the GPU in the numerator. Those candidates include rejected suffixes.

## Identify the kernels of one round

The runner in `crates/cuda/src/qwen4_runner.rs` launches a CUDA graph for common widths. A graph records a sequence of kernel launches and their dependencies. Replaying it reduces CPU dispatch overhead. The profiler can report the replay as one activity or expose individual nodes. We need nodes to distinguish sparse expert projections, dense projections, attention, target selection, cache updates and drafting.

The simplest procedure sums a kernel summary over the entire process. That procedure includes model setup, prompt processing and several output shapes. A second issue occurs when a dependent launch begins before the preceding kernel has finished. Summing node durations then counts some time twice.

The experiment uses Nsight Systems 2025.3.2 with node tracing. The retained [exporter](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/02-extract.py) reads `CUPTI_ACTIVITY_KIND_KERNEL`, resolves names with `StringIds`, and selects correlation IDs containing one `q4_df2_accept_advance` and one `q4_df2_selector_walk`. A temporary runner records the actual width, position, number produced and attention mode. Its accepted and proposed totals must reconcile with the application's own counters. The export checks graph geometry against the recorded width. Eager launches at a boundary remain outside the graph account.

```text
for graph in graphs_in_launch_order:
    covered = graph.start
    for node in graph.nodes_sorted_by_start:
        gaps += max(0, node.start - covered)
        new_time = max(0, node.end - max(covered, node.start))
        duration[group(node)] += new_time
        overlap += node.duration - new_time
        covered = max(covered, node.end)
    require sum(duration) + gaps == graph.end - graph.start
```

The first active kernel receives the overlapping interval. This convention preserves elapsed time. It does not predict the marginal saving from removing a particular kernel. An intervention requires a second trace and an application measurement.

The first capture matched 567 graphs and 516,329 nodes. The second matched 566 graphs and 515,420 nodes. The generated IDs remained equal in the independent target comparisons. Draft states can change which proposals match. A row-by-row subtraction between traces with different boundaries would misattribute the difference. We group first by input, width and whether the target attention index is active.

## The cost of the recent context

DFlash2 stores a sliding window of keys and values. Each new query attends to its valid past. At short contexts the number of valid keys grows with sequence position. After the window reaches 2,048 entries the amount of work per head is approximately constant. On this checkpoint the draft uses 16 query heads sharing two key/value heads and 128 components per head.

| Profile slice | First graph span, ms | Revised span, ms | First draft attention, ms | Revised draft attention, ms |
|---|---:|---:|---:|---:|
| Prose, width 4, dense target | 25.324 | 24.883 | 0.339 | 0.030 |
| JSONL, width 8, dense target | 34.984 | 32.825 | 2.909 | 0.172 |
| JSONL, width 16, dense target | 44.170 | 41.689 | 3.305 | 0.182 |
| JSONL, width 16, indexed target | 48.075 | 43.429 | 6.233 | 0.335 |

The final row has 40 rounds in each trace. The change in draft attention alone is 5.899 ms. The change in total span is 4.647 ms. Several other components took slightly longer in the second run. The kernel change in `0caab80` combines adjacent queries that share a key/value head and parallelizes the reduction over keys within one thread block. GB10-029 records the numerical tests and the release measurements. The independent [NInfer causal window plan](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/softmax_attention/sliding_window/plan.cpp#L67-L111) selects 24 splits per key/value head, 32 keys per tile and one reduction warp for eight positions at batch one. Both designs make more work available concurrently at this low batch size.

## Count the bytes required by routed experts

Qwen4 selects eight of 256 routed experts at each position in each of 40 layers. Two positions can choose the same expert. The CUDA path `Qwen4Cuda::launch_moe_and_shexp` prepares groups of assignments to the same expert. A descriptor covers at most eight rows. If expert $e$ receives $c_e$ assignments, the descriptor count is

$$
D = \sum_{e=1}^{256} \lceil c_e/8 \rceil.
$$

An expert has a gate and an up projection, each mapping 2,048 components to 512, and a down projection in the reverse direction. The packed weights use four bits per scalar and one scale byte per sixteen values. One logical read of these matrices uses $3\cdot2048\cdot512\cdot9/16=1{,}769{,}472$ bytes.

The diagnostic saves all selected IDs and descriptor counts. It adds two copies per layer and performs a host read after synchronization. We collect it separately. The [analysis](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/04-analyze.py) checks the descriptor identity and matches the ordered produced lengths before combining timing and counts.

| JSONL rows and regime | Descriptors per layer | Distinct experts | Experts for committed rows | Logical GB | Projection ms | Logical GB/s |
|---|---:|---:|---:|---:|---:|---:|
| 8, dense | 36.74 | 36.74 | 26.92 | 2.600 | 12.648 | 205.6 |
| 8, indexed | 37.61 | 37.61 | 16.42 | 2.662 | 12.924 | 206.0 |
| 16, dense | 58.07 | 57.02 | 39.66 | 4.110 | 19.500 | 210.8 |
| 16, indexed | 58.46 | 57.55 | 39.92 | 4.137 | 19.818 | 208.8 |

The GB10-001 streaming control sustained a median 235.77 GB/s. At that rate 4.137 GB would take 17.55 ms. The 2.27 ms difference is an estimate conditional on the traffic model. Physical traffic depends on cache hits, extra reads, layout and intermediate writes. The committed-only column is a retrospective measure. An implementation cannot choose the exact subset of accepted rows before target evaluation.

The [upstream grouped expert implementation](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.cu#L419-L483) also groups assignments by expert. Its [allocation policy](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.h#L16-L27) uses sixteen columns for small blocks and permits four-bit activations at larger loads. At eight rows it uses the sixteen-bit activation path. A comparison of source schedules cannot establish equal physical bytes or equal output distributions.

## Test the simplest scheduling change

Disabling verification above eight rows requires no new kernel. The hypothesis was that the reduction in active experts would offset the additional rounds. We ran both variants on the same 8,192-token response. The [ID check](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/05-compare.txt) requires equality against independent ordinary decoding.

| Maximum width | Rounds | Mean delivered | Mean ms | Decode tokens/s |
|---|---:|---:|---:|---:|
| 8 | 1,336 | 6.131 | 33.145 | 184.976 |
| 16 | 939 | 8.723 | 40.218 | 216.898 |

The decrease in cost per round was insufficient. The fixed-order pair is a useful rejection test. It has limited statistical precision. The earlier [[PROJECT REPORT - GB10-007 - Choosing how many draft tokens to verify on DGX Spark|Inkling width analysis]] uses the same decision criterion with a different architecture.

The [published single-request JSONL wave](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md) completed 8,191 decode tokens in 32.72 seconds. That is 250.336 tokens/s including the full wave. The separately reported steady rate is 251.3. The 939 local rounds would need to average at most 34.846 ms to fit the full wave, even before allowing time for prefill. Holding the measured 40.218 ms instead requires approximately 10.068 delivered tokens per round. This calculation gives a concrete objective for the history predictor in GB10-030. Hardware driver, CUDA version, model packing and draft head differ across the two projects.

## Reproducing the analysis

Start with the [six-stage experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/reference/02-experiment-log-and-numerical-results.md). It records the temporary runner, failed first build, profile commands and comparison hashes. From its scripts directory, run `python3 03-account.py base.json.gz`, repeat with `ring.json.gz`, then run `python3 04-analyze.py`. From the repository root, give `06-budget.py` a path to the neighboring NInfer clone. The compact graph and routing exports permit this analysis without access to the GPU.

## Later

- Collect physical memory counters if a new expert layout changes the descriptor calculation.
- Measure prompt-dependent acceptance on a full public corpus before extending the single-case claim.
- Evaluate concurrent requests independently because sharing expert weights across sequences changes the cost per delivered token.
