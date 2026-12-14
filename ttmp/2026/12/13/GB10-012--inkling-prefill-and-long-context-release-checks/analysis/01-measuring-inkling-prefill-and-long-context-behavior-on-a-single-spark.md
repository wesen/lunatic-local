---
Title: Measuring Inkling prefill and long context behavior on a single Spark
Ticket: GB10-012
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Prefill timer and long retrieval driver
    - Path: repo://crates/cuda/src/runner.rs
      Note: Saved prefixes and speculative commit timing
    - Path: repo://crates/serve/src/lib.rs
      Note: Assistant message boundaries
ExternalSources: []
Summary: Verify the optimized release against long input, sliding-window and reset cases using the same device.
LastUpdated: 2026-12-13T21:52:48.607985213-05:00
WhatFor: ""
WhenToUse: ""
---

# Measuring Inkling prefill and long conversations on DGX Spark

> [!summary] Two corrections to the measurement
> The Inkling benchmark counted 8,192 input tokens after restoring 4,096 from a snapshot. Full prefill measured **3,257.88 tokens/s**. A separate follow-up test had supplied different histories to plain decoding and DFlash2. After reconstructing the visible transcript, all 128 follow-up tokens agreed at both 8,192 and 31,744 input tokens. Speculation more than doubled the rate of generation on the longer answer. The first short answer was faster with plain decoding.

## What an input token contributes to timing

In an autoregressive model, prefill processes the supplied input sequence and predicts the first new token. The decoder then evaluates each newly selected token to predict another. A client interested in a short factual answer may spend nearly the entire request waiting for prefill. An application that requests code after a long conversation may spend more time on generation. Measuring one phase cannot establish the cost of the other.

These results cover one NVIDIA GB10, the native Inkling-2-Mini weights, the Inco DFlash2 drafter, greedy decoding and a single sequence. The direct tests used a release build with CUDA graphs and the draft vocabulary optimization from [[PROJECT REPORT - GB10-008 - Reducing the Inkling draft vocabulary on DGX Spark|the draft projection study]]. They use a 32,768-position context and a 4,096-token chunk. The comparison keeps the target weights and the prompt fixed within each pair. It addresses execution equivalence on these histories. It does not estimate long-context task accuracy on a population of documents.

Let $L$ denote the number of supplied prompt IDs, $C$ the number of IDs whose state the runner restores and $t$ elapsed time. The request processes $L-C$ new input positions. There are two useful rates.

$$
R_{\mathrm{effective}}=\frac{L}{t}, \qquad
R_{\mathrm{new}}=\frac{L-C}{t}.
$$

For uncached prompt throughput, arrange for $C=0$. For a cache benchmark, record $L$, $C$, $t$ and the state transferred during restoration. Even $R_{\mathrm{new}}$ includes the time spent restoring state. A single rate cannot distinguish a faster matrix multiplication from a reduction in the work performed.

## Detecting an unintended prefix hit

The original `perf_inkling --pp` warmed up a synthetic sequence, reset the runner and evaluated the same IDs repeatedly. The observed rates were plausible at two lengths. The third required almost no additional elapsed time for twice the input. Reversing the measurement order reproduced the effect.

| Input length | First order, tokens/s | Reverse order, tokens/s | Time implied by first order |
|---:|---:|---:|---:|
| 512 | 2,415.85 | 2,434.10 | 212 ms |
| 4,096 | 3,362.09 | 3,341.99 | 1,218 ms |
| 8,192 | 6,488.90 | 6,430.67 | 1,262 ms |

The CUDA method `InklingCuda::reset` resets the live position while retaining an eligible snapshot. When a prompt starts at position zero, `prefill` can reuse saved state if its token sequence is a strict prefix of the new sequence. Saving only at complete chunk boundaries leaves at least one input to evaluate. That input produces the first prediction. With chunk size $B$, the last eligible boundary is $B\lfloor(L-1)/B\rfloor$. At exactly 4,096 the boundary is zero. At 8,192 it is 4,096.

```mermaid
flowchart TD
    A["Warm up an 8192-token prompt"] --> B["Save local state at 4096"]
    B --> C["Reset the live position"]
    C --> D{"Do the saved tokens match?"}
    D -->|Yes| E["Restore 4096 and process 4096"]
    D -->|No| F["Process all 8192"]
    E --> G["Original benchmark counted 8192"]
    F --> H["Corrected benchmark counted 8192"]
```

Setting `INK_NO_PREFIX_CACHE=1` on the old executable produced 3,284.08 tokens/s. That control tests the diagnosis directly. A benchmark that always disabled the cache would also remove the cost of saving a snapshot in normal service. Instead the corrected driver increments the first synthetic ID between timed repetitions. The sequence begins with a valid ID well inside the vocabulary. Every timed pass thereby exercises the normal rejection of a nonmatching prefix.

```text
prompt = synthetic_input(L)
prefill(prompt)
start_timer()
for each timed repeat:
    increment the first input ID
    reset live position
    prefill(prompt)
report repetitions * L / elapsed
```

This change produced 3,268.56 and 3,245.29 tokens/s, and 3,239.17 with caching disabled. The final release repeats gave 3,256.22 and 3,257.88. Every comparison supports the explanation based on restored work. A short prompt contained within the first chunk would have missed the problem entirely.

## Visible output and committed device state

The retrieval test in `crates/cli/src/bin/perf_inkling.rs` embeds an archive code in a long generated text. It asks for the code and follows with a request for a Python binary search function and an explanation of complexity. The code was returned as the three IDs `[103905, 72398, 200010]`, including the end-of-message marker. Both modes returned these IDs at each tested length. The subsequent responses had only 13 and 21 equal positions out of 128. Counting just the initial uninterrupted run of matches gave 13 and 15.

To interpret the discrepancy, examine where the token callback runs. In plain decoding, the last prompt row predicts the first output. The second and third predictions require two additional forward steps. When the callback observes the third token and stops, the position is $L+2$. In the speculative path the target verifies a candidate block and commits the accepted state on the device. The host receives tokens from that block afterward. In the measured retrieval runs the position was $L+4$ at the same visible stop.

The original follow-up appended new user IDs to the runner at its current position. The attention inputs and positions therefore differed before the first follow-up prediction. Equal visible answers alone were insufficient evidence that the model was asked the same next question.

```mermaid
flowchart TD
    A["Same long input and same three visible answer IDs"] --> B["Plain position L + 2"]
    A --> C["DFlash2 position L + 4"]
    B --> D["Extract answer content before the stop"]
    C --> D
    D --> E["Append one canonical pair of turn delimiters"]
    E --> F["Append the user request and assistant header"]
    F --> G["Reset and evaluate the visible transcript"]
    G --> H["Compare every generated ID and final position"]
```

The fix implements the same turn boundary as `serve::Engine::render_chat_inkling_effort`. The benchmark copies content up to the first stop, adds `<|end_message|><|content_model_end_sampling|>` exactly once and then encodes the next question. The two possible stop markers and the answer cap all lead to one complete assistant turn. Only the end-of-message case occurred in these measurements. Rolling back an accepted GPU block would change the continuous decoding implementation and would still leave the need to supply the chat delimiters. The simpler solution for this benchmark is to submit the same visible transcript as a new request.

## Throughput at two prompt lengths

The 8,192-token input crosses both the draft model’s 2,048-position sliding window and a prefill boundary. The 31,744-token case reserves 1,024 positions inside the selected context for the next messages and separate timing loops. The driver checks that the constructed history plus 127 additional model steps and a 32-step control fit. The following rates are tokens per second. Each row is one observation, with the last column taken after normalizing the stop cases.

| Initial input | Mode | Retrieval prefill | Three-ID answer | Follow-up 128 | Follow-up repeat |
|---:|---|---:|---:|---:|---:|
| 8,192 | Plain | 3,273.9 | 64.77 | 45.45 | 45.45 |
| 8,192 | DFlash2 | 3,226.0 | 26.07 | 106.90 | 106.48 |
| 31,744 | Plain | 3,066.4 | 58.89 | 41.27 | 41.92 |
| 31,744 | DFlash2 | 3,100.8 | 23.02 | 94.29 | 90.33 |

The first complete comparison accepted 109 of 136 proposals at 8,192 and 110 of 128 at 31,744. The output sequences matched token for token. Both modes finished at 8,342 and 31,894 respectively. Relative to plain decoding the repeat gave factors of 2.34 and 2.15 for the follow-up. The first speculative round carries appreciable cost when only three IDs are required. The three-ID rate therefore answers a very different timing question.

This particular driver divides the number of returned tokens by wall time less prefill. The first token is counted in the numerator even though its prediction was part of prefill. To express a 128-token row as steps after the first token, multiply by $127/128$. For the three-token answer the analogous factor is $2/3$. Report the convention with the rate, especially when comparing to a streaming server or another implementation.

## The separate cost of serving a second request

An HTTP experiment used a public technical passage and asked for a six-digit code followed by its reversal. The first input had 6,935 IDs and the follow-up had 6,956. Both modes returned `485217` and `712584` respectively. In the original release the first request took 2,355.960 ms plain and 2,463.183 ms with DFlash2. The second took 442.508 and 2,463.764 ms. A correct follow-up sequence can still impose a large latency cost.

The runner had disabled prefix restoration when Inco DFlash2 was loaded. Its sliding keys and values occupy allocations separate from the target’s saved local state. Restoring only the target would leave the draft model reading values from a different point in the conversation. Both original HTTP responses also reported zero cached tokens, including the fast plain follow-up. Telemetry must be verified against the internal prefix decision. GB10-018 investigates both issues and checks the bytes in those allocations.

## A reusable procedure for another model

- Measure a partial chunk, a full chunk and multiple chunks. Reverse the order to test for a warm-up effect.
- Record input IDs or their digest, the restored length and the number of positions actually evaluated. Change an early ID to force a miss.
- Check both the visible transcript and the live position when a callback stops. Include the exact assistant terminators from the renderer.
- Compare every greedy output ID with fresh execution. Save the first differing index and the total number of equal positions separately.
- Measure a very short answer and a sustained one. Retain first-event and whole-request time in addition to generation throughput.

### Later

- Test the two alternate stop cases with deterministic synthetic outputs when modifying the chat renderer.
- Use more document positions and question types for any claim about retrieval quality beyond these cases.

## Reproduction and source references

Code revisions `c1e77d6` and `1c9b8e8` contain the two benchmark changes. The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/reference/02-experiment-log-and-numerical-results.md) identifies every input, source digest and command, including a failed workspace build and the package-scoped correction. See the [original timing and ID trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts/01-long.txt), [comparison program](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts/03-compare.py), [first corrected trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts/04-final.txt), [final release trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts/06-final.txt) and [HTTP comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts/05-summary.txt). The central APIs are `InklingCuda::reset`, `prefill` and `generate_stream` in `crates/cuda/src/runner.rs`, the retrieval and prefill modes of `crates/cli/src/bin/perf_inkling.rs` and the template in `crates/serve/src/lib.rs`.
