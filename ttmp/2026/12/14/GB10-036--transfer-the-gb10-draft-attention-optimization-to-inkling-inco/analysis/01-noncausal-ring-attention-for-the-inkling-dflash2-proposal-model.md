---
Title: Noncausal ring attention for the Inkling DFlash2 proposal model
Ticket: GB10-036
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Paired query reduction for both model families
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Dispatch by exact device and model shape
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Swapped slots and causal or noncausal references
ExternalSources: []
Summary: Test if the GB10-029 paired-query attention reduction also helps the noncausal five-layer Inco drafter used by Inkling-2-Mini.
LastUpdated: 2026-12-14T11:57:56.095672834-05:00
WhatFor: ""
WhenToUse: ""
---

# How paired draft attention changes Inkling inference on a DGX Spark

> [!summary]
> At 2,048 committed tokens, an Inkling draft attention call took 678.549 microseconds in the original implementation and 82.090 microseconds with two query heads per thread block. In the corrected release build, the faster kernel raised follow-up generation from 108.655 to 117.400 tokens/s at 8,192 input tokens and from 92.470 to 97.640 at 31,744. All 196 HTTP replies matched ordinary generation under the same target arithmetic. A much shorter benchmark showed no repeatable improvement.

## Which operation is being timed?

An Inkling request starts by processing the prompt. During speculative generation, the smaller Inco model proposes several possible continuation tokens in one forward pass. The target model then evaluates the proposed sequence. At temperature zero the verifier commits a prefix that agrees with its own choices. If a proposal differs, the target supplies its own token at the first disagreement. Each round advances by a variable number of tokens.

Inco receives information from previous target computations and evaluates a short block of draft positions. Its attention calculation needs two kinds of keys. Committed context appears in a circular buffer, which holds a fixed recent portion of earlier tokens. Keys for the current eight draft rows occupy a separate contiguous array. Processing a single draft position therefore requires combining scores over two physical data structures.

The [[PROJECT REPORT - GB10-029 - Parallel causal attention for the Qwen4 DFlash2 draft on DGX Spark|Qwen4 draft attention study]] demonstrated that partitioning the key positions across groups of threads can reduce the time for this operation. A reuse decision depends on two questions. Do the two models expose exactly the same keys to each query? Can the same block size keep enough threads active when the number of query heads sharing a key head changes?

## Define the visible positions before computing addresses

Let $c$ denote the number of committed positions, $t$ the draft row numbered from zero and $W=2048$ the configured window. For the two measured shapes, the committed keys occupy a half-open interval beginning at $a=\max(0,c+t-W+1)$ and ending at $c$. The causal Qwen4 path adds the draft rows through $t$. The noncausal Inco path adds every draft row. The lower limit still advances one position for each successive query.

| Query row with a full buffer | Committed keys | Draft keys, causal | Draft keys, Inco | Total for Inco |
|---|---:|---:|---:|---:|
| 0 | 2,047 | 1 | 8 | 2,055 |
| 1 | 2,046 | 2 | 8 | 2,054 |
| 7 | 2,040 | 8 | 8 | 2,048 |

Applying a second 2,048-key limit to the combined list would silently discard valid context from seven rows. Reusing the causal upper bound for Inco would instead remove information from later draft positions. The [visibility calculation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/scripts/00-masks.py) compares the explicit model and the address calculation at the first token, near wraparound and after multiple complete turns of the buffer.

```mermaid
flowchart TD
    A["Input batch index b and draft row t"] --> P["Read committed length c and physical slot"]
    P --> C["Committed interval starts at max of zero and c plus t minus 2047"]
    P --> D["Draft interval starts at c"]
    C --> R["Read slot times 2048 plus position modulo 2048"]
    D --> E{"Causal attention"}
    E -->|Yes| Q["Read draft rows zero through t"]
    E -->|No| I["Read draft rows zero through seven"]
    Q --> M["Accumulate scores over both intervals"]
    I --> M
    R --> M
```

A physical slot identifies persistent memory. A batch index identifies the current request order. The kernel uses the slot to read committed keys and the batch index to read new keys. The integration test exchanges the two slot IDs and gives large scores to the oldest eligible positions. A test that always used identical slots and batch indices could miss both mistakes.

## How two query heads share the work

A query head has 128 components. A key head supplies the same key and value vectors to several neighboring queries. Grouped-query attention in Inco has 32 query heads and eight key heads. The original implementation ran one block for a key head and assigned a warp to each of its four queries. A warp followed the entire list of eligible keys in order.

The selected kernel runs 256 threads per block. It groups them into sixteen sets of sixteen lanes. One set processes every sixteenth key, and each lane holds eight components. A 16-byte aligned load supplies eight BF16 components. The block handles two neighboring query heads sharing a key head. The two queries have independent dot products and softmax state. Reading each key and value once per pair reduces repeated work within the block.

```text
first = max(0, committed + query_row - 2047)
end = committed + (query_row + 1 if causal else draft_rows)
for p in first + group, first + group + 16, ... while p < end:
    if p < committed:
        k, v = ring[slot, p mod 2048, kv_head]
    else:
        k, v = draft[batch, p - committed, kv_head]
    for each of the two queries:
        score = reduce_sum(query_fragment * key_fragment) / sqrt(128)
        update_group_softmax(score, value_fragment)
synchronize()
normalize_and_merge_the_sixteen_groups()
```

To merge independently computed softmax results, each group retains its maximum $m_g$, unnormalized mass $s_g$ and weighted value vector $u_g$. For a new key with score $x$, the group sets $m'=\max(m_g,x)$, rescales the previous mass and numerator by $\exp(m_g-m')$ and adds the new terms with weight $\exp(x-m')$. Once every group finishes, the block computes $M=\max_g m_g$. It writes

$$
y = \frac{\sum_g \exp(m_g-M)u_g}{\sum_g \exp(m_g-M)s_g}.
$$

A group with no assigned key has zero mass and a zero numerator. At least one draft key is always present. The block stores group statistics in shared memory, synchronizes, computes the normalized group weights, synchronizes again and writes the 128 output channels for each of the two queries.

The [CUDA implementation](https://github.com/wesen/lunatic-local/blob/72613cda8cecd1609045e538dcee242ab932d075/crates/cuda/cu/qwen4_dflash2.cu#L351-L429) defines one templated computation. The [Rust dispatch](https://github.com/wesen/lunatic-local/blob/72613cda8cecd1609045e538dcee242ab932d075/crates/cuda/src/qwen4_dflash2.rs#L851-L863) selects the corresponding wrapper on SM 12.1a for the two measured combinations of heads, head width, window and causality. Other combinations retain the existing generic launch. The wrapper suffixes `g8` and `g4` describe the number of queries per key head. Both kernels process two queries per block.

## Choose the geometry from measurements

The [device measurements](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/scripts/01-bench.txt) include six lengths, comparison against a double-precision evaluation and three CUDA sanitizer tools. The following microseconds refer to one invocation. A smaller value is better.

| Committed tokens | Serial | Two heads | Four heads |
|---:|---:|---:|---:|
| 0 | 5.290 | 5.927 | 4.134 |
| 150 | 55.275 | 10.283 | 10.220 |
| 1,024 | 343.885 | 42.985 | 38.983 |
| 2,048 | 678.549 | 82.090 | 76.005 |
| 8,342 | 678.661 | 82.187 | 75.857 |

The four-head variant saved another 6.085 microseconds at a full window. It required 128 registers per thread and 33,536 bytes of shared memory per block. The two-head implementation required 83 registers and 16,768 bytes. We retained the shared two-head implementation. This choice avoids maintaining a second reduction for an incremental saving that has yet to demonstrate a measurable request-level benefit.

Changing the order of floating-point additions changes some BF16 output words. At 2,048 tokens, 15 Inco elements differed from the serial result. The root mean squared errors against the double-precision computation were 0.0000628259084 and 0.0000628259065. The six causal Qwen4 comparisons matched the earlier paired implementation exactly. Memory, race and synchronization checks reported no errors. Whether the verifier commits the same tokens requires an additional experiment.

## Measure the complete request

The two release builds differ at the Inco dispatch. Both include the operator repair described in the [[PROJECT REPORT - GB10-046 - Evaluating Inkling directly from its quantized checkpoint on DGX Spark|independent checkpoint evaluation]]. Each trial starts a new process. The order is serial, paired, paired, serial. This order places each implementation once near the beginning and once near the end. Each long-context trial verifies the retrieval answer and a subsequent 128-token continuation against ordinary decoding.

| Measurement | Serial, tokens/s | Paired, tokens/s | Relative change |
|---|---:|---:|---:|
| Direct 128-token generation | 144.605 | 143.535 | −0.74% |
| Follow-up after 8,192 inputs | 108.655 | 117.400 | +8.05% |
| Follow-up after 31,744 inputs | 92.470 | 97.640 | +5.59% |
| Short HTTP median | 82.814 | 83.354 | +0.65% |
| Mean of eight category medians | 113.088 | 116.438 | +2.96% |
| All category responses, pooled decode | 98.013 | 102.133 | +4.20% |
| All category responses, pooled wall time | 91.561 | 95.215 | +3.99% |

A category median gives equal influence to each category. The pooled decode calculation sums completion counts after subtracting the first token of each response and divides by total time after first events. Wall time includes the initial wait. These three summaries answer different questions about the same 40 requests. Each category run produced 7,991 completion tokens, with reasoning disabled and no cached prompt tokens reported.

The [earlier short trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/scripts/00-masks.txt) assigned only 0.654% of elapsed graph time to these calls. Even removing every call would have raised that rate by about 0.66% at unchanged acceptance. In the original arithmetic, a first short run appeared to regress by 4.29%. Ten ordered comparisons gave a geometric mean change of −0.159% with a 3.013 percentage point sample standard deviation. The measured short differences are insufficient evidence for a policy that switches by context length.

## Keep an ordinary control for each target

After the learned-scale correction, none of nine short responses and only 13 of 40 category responses retained their previous text digest. Reusing the original ordinary answers would have attributed the changed target computation to the new draft kernel. The [fresh ordinary control](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/scripts/06-control.txt.gz) isolated the effect. All 36 short and 160 category replies matched under the registered checks. Both five-prompt direct runs passed. The [complete reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/scripts/06-renew-summary.txt) records both orderings and every rate.

The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/reference/02-experiment-log-and-numerical-results.md) includes compilation commands, generator hashes, probe geometries, run order, sanitizer output and exact definitions. To reproduce the result, run `04-reduce.py` from the repository root with `06-renew.txt.gz` and `06-control.txt.gz` from this ticket. The first argument contains both implementations. The second supplies ordinary generation on the same target.

## Later

- Test the four-head variant end to end if a future trace assigns substantial time to this operation.
- Recompute the visibility bounds and resource use for any new head width or window before adding a dispatch case.
