---
Title: How native DFlash2 can preserve the target sampler at each generated position
Ticket: GB10-024
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda.rs
      Note: Permanent sampled parity harness
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Sampled target rows, seed offsets and tail
ExternalSources: []
Summary: Keep one random draw per output position while allowing the native Qwen4 drafter to suggest useful continuations.
LastUpdated: 2026-12-13T23:35:46.164047976-05:00
WhatFor: ""
WhenToUse: ""
---

# Seeded target verification with DFlash2 on Qwen4

> [!summary]
> The native Qwen4 worker originally ran zero speculative rounds when a request used positive temperature. On the single-slot GB10 path the worker can now sample the target at every proposed position. It preserves the ordinary random sequence through rejection and can finish a request within the context space reserved for verification. With the later attention and sampler fixes, the two paths produced identical token sequences in both 8,192-token trials.

A request to `/v1/chat/completions` can ask for the most likely token at every position by setting temperature to zero. With positive temperature the client can instead ask for a sample from a filtered probability distribution. Those requests exercise different parts of an inference engine. A decoder that proposes tokens in blocks can reduce the number of target evaluations per emitted token. It also has to define which random choice corresponds to each position.

The scope here is a native Qwen4 target, a DFlash2 drafter, one physical slot on NVIDIA GB10, one request and an explicit seed. The test uses temperature 0.6, top-k 20, top-p 0.95 and min-p 0 for the public structured case. It includes a second parameter set, positive and negative presence penalties in subsequent work, callbacks, repeated requests, small context limits and seeds close to the unsigned 64-bit boundary. Existing greedy dispatch continues independently.

## The starting behavior

The first test used the same checkpoint, prompt IDs, seed and 512-token limit twice, with and without the drafter. The draft-enabled run reached 52.505 tokens/s and the ordinary run 56.411. The important observation in [the baseline transcript](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/01-before.txt) was the round count. Every positive-temperature request ran zero rounds. Only a greedy code example entered verification.

A parity check by itself would have passed. Both measurements were effectively ordinary decoding. The permanent CLI regression therefore requires evidence of speculative work as well as equality. This is a useful pattern for testing any optional acceleration where the ordinary path is also valid.

## One draw per emitted position

Let $x$ be the accepted history and let $a$ be the most recently emitted token. A verification block of width $w$ starts with $a$, followed by up to $w-1$ proposals. The target's first row returns its choice after $x,a$. The second row conditions on $x,a,d_1$, and so on. If $d_1$ differs from the first target choice, every later row represents a different history from the one the user will receive.

The worker compares each proposal with a draw from the **target** distribution, in order. At the first mismatch it emits the target choice and stops using the block. When all proposals agree, the final target row provides one more token. This procedure needs no estimate of the drafter's probability distribution. A probability-ratio rejection sampler is another valid design. It needs the drafter's probabilities and a correction distribution on rejection. Here the existing GPU acceptance code already compares IDs, and exact replay of the ordinary sampled sequence is especially valuable during development.

```mermaid
flowchart LR
  A["Anchor a"] --> B["Guess b"]
  B --> C["Guess c"]
  C --> D["Guess d"]
  A --> E["Target b"]
  B --> F["Target u"]
  C --> G["Unused row"]
  D --> H["Unused row"]
  E --> I["Emit b"]
  F --> J["Emit u and restart from u"]
```

In this example $b$ agrees and $u$ differs from $c$. Two inputs, $a$ and $b$, have now been processed by the target. Two outputs, $b$ and $u$, are available to the client. The next anchor $u$ still needs its own target evaluation. Confusing processed inputs with emitted outputs would advance the context by the wrong token.

For an initial seed $s$, use an unsigned 64-bit sequence with step `0x9E3779B97F4A7C15`. The existing ordinary sampler uses this step with wrapping arithmetic. If $e$ outputs have already been emitted, row $i$ receives $s+(e+i)\times\mathrm{step}$ modulo $2^{64}$. A rejected row can be computed without consuming any future position in that sequence. Replaying the same position on the corrected history uses the same seed.

```text
first = prefill_and_sample(prompt, seed)
emit(first)
anchor = first
emitted = 1
while there is room for a verification round
    block = [anchor] followed by proposals
    for each row i
        seed_row[i] = wrapping_seed(seed, emitted + i)
    target_ids = sample_target(block, settings, seed_row)
    count = 1 + length_of_matching_proposal_prefix(block, target_ids)
    commit_model_inputs(block[0:count])
    for token in target_ids[0:count]
        emit(token) and obey the caller's stopping condition
        emitted += 1
        anchor = token
finish any remaining positions with ordinary target steps
```

By induction, suppose the history before a round equals the ordinary history. The first row has the same inputs and seed as the ordinary next step. Each equal proposal makes that statement true for the next row. The mismatching target choice is still the ordinary choice, and the following rows are discarded. This argument depends on identical numerical target state. Precision or attention dispatch that changes the target invalidates the premise.

## Reusing the CUDA worker

The implementation in `e2c5832` extended `Qwen4Cuda::generate_stream` in `crates/cuda/src/qwen4_runner.rs`. The worker already had storage for sampling parameters and seeds. Its target projection and `ink2_sample_rows_f32` can evaluate several rows in one launch. Reusing them avoids transferring a vocabulary-sized logit array to the CPU at every position. The same ordering and probability filters apply to the ordinary and speculative calls.

- `prefill_slot` initializes model state and returns the first target token. The callback can end the request here.
- `sample_seed` selects the seed for an absolute emitted position. `launch_sampled_head` projects hidden states and writes sampled IDs to the device output buffer.
- `run_df2_round` selects the graph by width, attention mode and `VerifyHead`. A graph captured with the greedy reduction needs different work from a graph with a sampled projection. Changing the seed only changes the contents of the existing device buffer.
- `q4_df2_accept_advance` in `crates/cuda/cu/qwen4_dflash2.cu` identifies the matching prefix. `q4_gdn_commit_all` and `q4_ple_commit_hist` keep recurrent state and token history consistent with the retained inputs.
- `CudaSpecStats` counts full verified work. The callback may stop partway through the final block. The number of tokens sent to the client can consequently be less than the number of verified outputs.

## The remaining context is usable

Block verification needs room for temporary positions. A 512-token context with a 150-token prompt exposed an early exit. The first implementation returned 329 tokens and the ordinary call returned 361. Every emitted ID agreed. Both the initial and corrected attempts used 45 rounds and accepted 283 out of 539 proposed tokens.

Commit `71ef538` continues with the ordinary loop after a new speculative block no longer fits. That loop already has a valid next anchor and uses the same position-derived seed. The [corrected trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/04-summary.txt) reaches 361 of 361 IDs. Reducing the width until the very last position would introduce more graph shapes and edge conditions at a point where little speculative work remains.

## What the long test revealed

The first 512-token structured result improved to 142.139 tokens/s versus 57.066 for ordinary sampling. All eight paired cases agreed. The first 8,192-token test reached 200.583 tokens/s but differed after 5,683 identical outputs. That measurement is excluded from verified results.

[[PROJECT REPORT - GB10-026 - Deterministic top-k sampling on the Spark and the first unequal token|The CUDA sampler study]] shows the two different probability distributions reconstructed at the first unequal token. [[PROJECT REPORT - GB10-027 - Why Qwen4 verification must stop at the attention boundary|The attention-boundary study]] explains why the hidden states already differed. A block crossing the 2,048-position attention budget used one attention policy for positions that needed two. Ending the first block at the boundary restored the premise required by the argument above.

| Corrected direct test | Matching IDs | Rounds | Accepted / offered | Speculative tokens/s | Ordinary tokens/s |
|---|---:|---:|---:|---:|---:|
| Short structured | 512 | 67 | 444 / 837 | 179.169 | 56.677 |
| Long without presence penalty | 8,192 | 905 | 7,293 / 12,668 | 187.591 | 54.973 |
| Long with unit presence penalty | 8,192 | 940 | 7,258 / 12,928 | 180.308 | 54.936 |

These rates divide generated intervals by the measured verification or ordinary loop time. They exclude prefill and initial proposal work. A CPU build overlapped these development measurements. The [independent release service trial](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/08-summary.txt) includes the entire request and gives 182.646 decode intervals/s. [[PROJECT REPORT - GB10-030 - Predicting repeated records during Qwen4 decoding on a single DGX Spark|The later repeated-record experiment]] measures additional proposal improvements in both orders.

## Reproducing the result

Use the exact inputs and binary revisions in [the scientific record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/reference/02-experiment-log-and-numerical-results.md). The short built-in test is available directly on a CUDA build.

```sh
target/release/perf_qwen4_cuda --model weights/q4 --draft weights/draft \
    --ctx 16384 --chunk 4096 --verify-sampled
target/release/perf_qwen4_cuda --model weights/q4 --draft weights/draft \
    --ctx 16384 --chunk 4096 --verify-parity
```

The [recorded CLI run](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/05-check.txt) passed three sampled and three greedy comparisons. For an implementation change, also run the [extended test client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-probe.rs) and compare full ID vectors in [the corrected long controls](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-summary.txt). Check accepted proposal counts, emitted length, callback position and the first differing ID separately.

## Later

- Concurrent sampled decoding needs a separate audit of slot ownership and the seed assigned to each request.
- Lower acceptance on prose makes the initial proposal and graph cost significant. A policy for shortening or bypassing verification needs paired service measurements.
- Other architectures need their own state-boundary tests before enabling this dispatch beyond the measured single-slot GB10 domain.
