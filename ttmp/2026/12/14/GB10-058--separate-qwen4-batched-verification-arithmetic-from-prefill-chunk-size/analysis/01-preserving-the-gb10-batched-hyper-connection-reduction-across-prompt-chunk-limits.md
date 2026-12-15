---
Title: Preserving the GB10 batched hyper-connection reduction across prompt chunk limits
Ticket: GB10-058
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Select and allocate split-K partials together for the GB10 batch
ExternalSources: []
Summary: Keep the GB10 Qwen4 batched decode reduction independent of a prefill-only buffer limit.
LastUpdated: 2026-12-14T18:51:06.849311164-05:00
WhatFor: ""
WhenToUse: ""
---

# How the Qwen4 prefill chunk changed batched CUDA results on DGX Spark

> [!summary]
> A Qwen4 prompt of 46 tokens fit inside both a 64-token and a 2,048-token prefill chunk. Changing the configured capacity still changed the returned tokens. The host used that capacity to choose the reduction order for two phases of inference. Restoring the default order in both phases reproduced 8,646 output positions across 16 trials. The largest measured increase in temporary storage was 1,064,960 bytes. This study concerns repeatability under a memory setting. It does not measure language quality.

## Reproducing a change in generated text

On one NVIDIA GB10, a developer can lower the prompt chunk size to reduce the memory needed for intermediate tensors. The chunk controls how many input positions the target model processes at once. For example, a 4,000-token prompt requires two invocations at the 2,048 setting. The second invocation consumes attention and recurrent state produced by the first. A smaller chunk can change the arithmetic by introducing additional calls, each with a different matrix shape.

The case examined here removes that explanation. The input requests a Python implementation of an LRU cache and five unit tests. Its rendered length is 46 tokens. Both configurations process the prompt in one call. The test duplicates it across a batch, generates a first token and runs three rounds of speculative decoding. In this procedure a draft model proposes tokens, the target evaluates several positions together, and the runner commits the verified prefix and a target token. The accepted history determines the next round.

The first difference appeared while measuring [[PROJECT REPORT - GB10-043 - Sizing Qwen4 verification buffers from reachable batch shapes|the capacity of Qwen4 verification buffers]]. Identical slots within a run agreed. Comparing two runs with different prompt capacities revealed different answers. With two active requests and a fixed final candidate block, the original default emitted token 18904 at zero-based output index 14. The small configuration returned 14856 followed by 1120. The test compares numeric IDs because decoding to a string can obscure where two sequences initially differ.

## The connection between the prompt and the verifier

The native runner allocates temporary GPU buffers when it opens a model. A slot holds the persistent state for one request. A batch is a set of slots being evaluated in one forward pass. If the runner verifies a block of width $W$ in $B$ active slots, the target sees $M=B W$ rows. Two slots and sixteen proposals already give a 32-row matrix. No relation to the configured prompt chunk follows from that calculation.

One important projection belongs to the Hyper-Connections (HC) computation. The target carries several residual streams through each layer. In the tested model, four streams of 2,048 elements produce an 8,192-element input per position. The down projection produces 256 low-rank coordinates and, where needed, four additional injection coordinates. An intermediate buffer holds the floating-point results before the CUDA code combines partial sums, applies the activation and separates the coordinates. The relevant entry points are [the Rust projection dispatch](https://github.com/wesen/lunatic-local/blob/c7f0b780403ebb36ecc27d2c6511b5119cceae0d/crates/cuda/src/qwen4_runner.rs#L1120-L1182) and [the CUDA activation and split](https://github.com/wesen/lunatic-local/blob/c7f0b780403ebb36ecc27d2c6511b5119cceae0d/crates/cuda/cu/qwen4_hc_ple.cu#L216-L261).

For one input row and output coordinate the mathematical operation is

$$
y_{ij}=\sum_{k=0}^{8191}x_{ik}w_{jk}.
$$

A split-K implementation partitions the input coordinates into groups, computes a partial sum per group and combines the partials. Four groups can keep additional thread blocks busy on a small output matrix. They also require storage for four sets of partials. Each addition has limited precision. Reordering the sums can therefore change some output coordinates even with identical input bytes. Later nonlinear operations and the decision between two close candidate tokens can make the difference observable. A change in the token sequence alone does not establish which particular coordinate determined the decision.

```mermaid
flowchart TD
    P["46 input positions"] --> H["HC projection during prompt processing"]
    H --> S["State for the first request"]
    S --> C["Copy identical state to the other slots"]
    C --> V["Target verification with B times W rows"]
    V --> R["HC projection during verification"]
    R --> D["Accept a prefix and commit the next token"]
    D --> V
    T["Original prompt capacity"] -.-> H
    T -.-> R
```

The [upstream launch condition](https://github.com/wesen/lunatic-local/blob/9ce565ee775e8e487afc2bd94ff631d555b9a2e9/crates/cuda/src/qwen4_runner.rs#L948-L954) permits a split when $M>16$ and $4M\leq C$, where $C$ is the effective chunk. The condition also checks the projection width and a runtime switch. With $C=64$ no eligible row count meets both inequalities. With $C=2048$ the general path can use four partials for 17 through 512 rows. The difference affects both the 46-row prompt and a 32-row verifier. The conditional is present in upstream source. The observed token changes and the repair are specific to the Spark work studied here.

## Identifying the two affected phases

Disabling splitting throughout the experiment made the disagreement disappear in the first diagnostic. That simple change would also alter the reference computation for the normal chunk. The acceptance criterion instead preserves the existing 2,048-row result at each batch size. This makes the previous default a reproducible reference without claiming that one reduction is mathematically more accurate.

The first repair applied the reference rule during verification. Its isolated shape tests passed. On the GPU only one of seven active batch sizes matched the reference under each final-proposal policy. To investigate this failure, the next experiment varied the policy independently at the two phases. Every trial retained the same 46-token prompt. The first round used width eight. The second explicitly extended the candidate block to sixteen, exercising the larger shape. The last round used either fixed candidates or the ordinary draft output at width eight.

| Prompt reduction | Verification reduction | Fixed final candidates | Ordinary final candidates |
|---|---|---:|---:|
| Original small chunk | Original small chunk | 4/7 | 1/7 |
| Original small chunk | Default | 1/7 | 1/7 |
| Default | Original small chunk | 4/7 | 0/7 |
| Default | Default | **7/7** | **7/7** |

Each count requires the complete sequence and the per-round positions to match. The seven active batch sizes were 2, 8, 5, 9, 16, 32 and 64. The last five used the same 64-slot allocation. The table shows why a local launch test missed the problem. A verifier with the desired arithmetic can consume a different initial state. The [factorial output](https://github.com/wesen/lunatic-local/blob/810f9837be33396da4d982c3fe7939b604072b01/ttmp/2026/12/14/GB10-058--separate-qwen4-batched-verification-arithmetic-from-prefill-chunk-size/scripts/03-comparison.txt) retains the first divergent IDs for each failed comparison.

## Planning the temporary storage

The implemented rule applies to the single-device SM121a runner with more than one configured slot. Other devices, tensor parallelism and ordinary one-slot operation retain their previous capacity rule. The existing specialized rowwise kernels and the projection's support checks remain in the dispatcher.

Let $V$ be the maximum verification rows from `verification_rows` and $U=\max(C,V)$. The largest supported batch draft in this test has sixteen positions per slot. A lower bound of 64 rows covers existing shared outputs. The largest four-way operation that the default can select is $2048/4=512$ rows. Consequently the partial limit $L=4\min(U,512)$ suffices for the desired split calls. Large unsplit projections still need space for every input row.

```text
rows = verification_rows(configured_slots, has_draft)
largest_call = max(effective_chunk, rows)
limit = effective_chunk
if device == Sm121a and single_device and configured_slots > 1
    limit = 4 * min(largest_call, 512)
allocate_rows = max(largest_call, 16 * 8, 2 * MAX_VERIFY_W, limit)
for each projection with M rows
    requested_splits = hc_down_splits(M, limit)
    launch_hc_mix(..., requested_splits, ...)
```

The two other bounds preserve space required by the existing small-row, eight-partial kernel and two-partial verification. This calculation changes a single buffer. Enlarging the entire target scratch allocation would recover the same space at a substantially greater memory cost. The [selection helper and tests](https://github.com/wesen/lunatic-local/blob/c7f0b780403ebb36ecc27d2c6511b5119cceae0d/crates/cuda/src/qwen4_runner.rs#L35-L81) and [allocation site](https://github.com/wesen/lunatic-local/blob/c7f0b780403ebb36ecc27d2c6511b5119cceae0d/crates/cuda/src/qwen4_runner.rs#L875-L907) expose both sides of the calculation.

For two slots with a chunk of 64, $V=64$. The previous minimum of 128 partial rows rises to 256. The extra allocation is $128\cdot260\cdot4=133120$ bytes. A trial that considered only $V$ failed at a prompt length of 65 because that call requires 260 partial rows. Including $C$ in $U$ covers the prompt as well.

## What the replay establishes

| Slots | Tested chunks | Additional bytes at the smallest chunk | IDs checked across all trials |
|---:|---|---:|---:|
| 2 | 64, 2,048, 4,096 | 133,120 | 144 |
| 8 | 64, 2,048, 4,096 | 399,360 | 696 |
| 64 | 64, 2,048 | 1,064,960 | 7,806 |

At 64 slots the runner caps the chunk at 2,048. The device harness verifies agreement of all duplicate slots before logging a representative sequence. The totals count each returned position including its first anchor. The 8,646 positions include copies of the same prompt. They must not be treated as thousands of independently sampled inputs. The original small setting differed in five of six combinations of slot count and final-candidate policy. The joint treatment matched every default sequence in the table. Paired prompts of lengths 65, 512 and 513 contributed 34 additional matching IDs.

For reproduction, read [H01 through H07](https://github.com/wesen/lunatic-local/blob/810f9837be33396da4d982c3fe7939b604072b01/ttmp/2026/12/14/GB10-058--separate-qwen4-batched-verification-arithmetic-from-prefill-chunk-size/reference/02-experiment-log-and-numerical-results.md) and run [the comparison program](https://github.com/wesen/lunatic-local/blob/810f9837be33396da4d982c3fe7939b604072b01/ttmp/2026/12/14/GB10-058--separate-qwen4-batched-verification-arithmetic-from-prefill-chunk-size/scripts/04-check.py) with [the first trial log](https://github.com/wesen/lunatic-local/blob/810f9837be33396da4d982c3fe7939b604072b01/ttmp/2026/12/14/GB10-058--separate-qwen4-batched-verification-arithmetic-from-prefill-chunk-size/scripts/01-trial.txt.gz) and [the joint replay](https://github.com/wesen/lunatic-local/blob/810f9837be33396da4d982c3fe7939b604072b01/ttmp/2026/12/14/GB10-058--separate-qwen4-batched-verification-arithmetic-from-prefill-chunk-size/scripts/04-replay.txt.gz). Compare its output to [the committed summary](https://github.com/wesen/lunatic-local/blob/810f9837be33396da4d982c3fe7939b604072b01/ttmp/2026/12/14/GB10-058--separate-qwen4-batched-verification-arithmetic-from-prefill-chunk-size/scripts/04-summary.txt). Both raw inputs carry their uncompressed digests in the summary. The first host-side failing example and the failed verification-only treatment are retained so that a future change can be checked against the original problem.

## Later

- Compare a single request and a batch on independent prompts. The present control holds the batch shape fixed across chunk settings.
- Measure prompts crossing chunk boundaries separately. They introduce additional target calls and can change the arithmetic through a different mechanism.
- Measure response quality with a scored workload before interpreting differences between two valid floating-point schedules as improvements in quality.
