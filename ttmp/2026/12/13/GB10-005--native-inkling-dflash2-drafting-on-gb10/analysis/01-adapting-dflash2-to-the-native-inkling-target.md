---
Title: Adapting DFlash2 to the native Inkling target
Ticket: GB10-005
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: CLI and exact ID checks
    - Path: repo://crates/cuda/src/engine.rs
      Note: Single-device loader
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Shared draft engine
    - Path: repo://crates/cuda/src/runner.rs
      Note: |-
        Target, tap capture and commit
        Target feature commits and native draft dispatch
    - Path: repo://crates/serve/src/lib.rs
      Note: Explicit draft in the server
    - Path: repo://ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/00-weights.txt
      Note: Pinned model and all tensor shapes
ExternalSources: []
Summary: Add an explicit Inco DFlash2 drafter to native Inkling inference. Measure target agreement and effective progress against DSpark.
LastUpdated: 2026-12-13T19:54:48.330141932-05:00
WhatFor: ""
WhenToUse: ""
---

# Native DFlash2 drafting for Inkling on DGX Spark

> [!summary]
> Adding Inco's five-layer draft model to the native CUDA path increased mean decode throughput on a short binary-search request from 48.05 to 124.93 tokens per second. The same change on three streamed questions produced a smaller gain over the bundled DSpark drafter, from 66.03 to 72.40 tokens per second. The distinction follows from the costs of a verification round and the number of output tokens it commits. A failed first implementation illustrates a second distinction. It matched every target token and accepted almost no proposals.

## The inference problem

A language model takes a sequence of input token IDs and computes a vector of scores for the next ID. A greedy decoder selects the largest score, appends its ID and runs the model again. Once the input prompt has been processed, each new prediction normally requires a forward pass over the parameters used by one token. On a single NVIDIA GB10 this is expensive even for a mixture of experts, because every active expert must read its weights from a memory system shared with the CPU.

Speculative decoding introduces a second model. It predicts possible future inputs to the target, so the target can evaluate several consecutive positions in parallel. The target still determines which IDs become visible. When the predictions agree with the target for several positions, some of the weight reads serve several outputs. When they disagree immediately, the cost of predicting and evaluating the extra rows produces no additional output.

Our experiment concerns one CUDA GPU, one server slot, the native [Inkling-2-Mini checkpoint](https://huggingface.co/thinkingmachines/Inkling-2-Mini/tree/ed40e7da625f594fc9c4990f5f66be24873c22d7), the [Inco DFlash2 checkpoint](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/tree/4f9088ea66c21f2b99ed657d1941c306b03e84d2), a context capacity of 32,768 and zero temperature. There is no speculative margin. The target uses the engine's fast weight and cache settings. The reference for exactness is sequential greedy decoding with those same target settings. A change to the target's weight format or reduction order could change that reference.

The preceding investigation, [[PROJECT REPORT - GB10-004 - Why two greedy Inkling decoders disagreed on DGX Spark|Why two greedy Inkling decoders disagreed on DGX Spark]], established which target operations had to agree across verification widths. Here we hold those operations fixed.

## A worked verification round

Let `p` be the number of inputs already consumed by the target. The score from the final prompt row gives the first generated token, called the anchor. The anchor is already known and can be sent to a client. It has not yet been processed as an input. The draft model takes that anchor and predicts seven subsequent tokens in one call. The target can now evaluate the anchor followed by some or all of those guesses.

In the following example, the selected width is four. The target predicts the first two guesses correctly. It gives a different answer for the third.

| Input row | Input ID | Target prediction | Action |
|---:|---:|---:|---|
| 0 | 12, the anchor | 31 | Accept the draft ID 31 |
| 1 | 31 | 48 | Accept the draft ID 48 |
| 2 | 48 | 71 | Emit 71 in place of the guess 52 |
| 3 | 52 | Unused | Discard state derived from 52 |

The new visible sequence segment is 31, 48, 71. The consumed input segment is 12, 31, 48. Both have length three. The new anchor is 71. This difference between emitted and consumed IDs determines which hidden states the draft can reuse on its next call.

```mermaid
flowchart TD
    A["Target state after p input IDs"] --> B["Known anchor and seven mask positions"]
    B --> C["One DFlash2 proposal pass"]
    C --> D["Choose a verification width"]
    D --> E["Target predicts one ID per input row"]
    E --> F["Count consecutive matching guesses"]
    F --> G["Commit anchor and accepted input rows"]
    F --> H["Emit matches and one target prediction"]
    G --> I["Update the draft context from target features"]
    H --> J["Use the last prediction as the next anchor"]
    I --> B
    J --> B
```

The implementation can also extend a proposal using a repeated suffix in the existing sequence. That explains measured widths above eight. The learned model still predicts only seven new IDs. Every added suffix row must pass the same verification.

## How the draft obtains its context

Inkling revisits physical layers. A visit number identifies a point in that execution order, so two visits to the same parameter set need not produce the same hidden state. Inco's configuration selects four feature locations. The first three are visits 5, 23 and 41. Index 48 denotes the final normalized state. Using physical layer numbers for all four would select a different input.

For a hidden width of 2,304, each consumed token supplies 9,216 BF16 feature values. The target already captures these features for DSpark. The new CUDA entry point `ink2_df2_pack_taps` copies the four separate arrays into contiguous rows. The draft projects each concatenated row into 2,304 channels with a learned matrix, normalizes the result and forms per-layer keys and values. It keeps 2,048 positions in each circular buffer. This history represents past target inputs. It is separate from the temporary keys and values for the block currently being proposed.

```mermaid
flowchart LR
    V1["Visit 5"] --> P["Pack four vectors per row"]
    V2["Visit 23"] --> P
    V3["Visit 41"] --> P
    V4["Final normalized row"] --> P
    P --> FC["9216 to 2304 projection and RMSNorm"]
    FC --> KV["Five pairs of context key and value rings"]
    KV --> ATT["Grouped query attention"]
    ID["Anchor and mask IDs"] --> EMB["Target embedding and learned RMSNorm"]
    EMB --> BL["Eight draft rows"]
    BL --> ATT
    ATT --> O["Draft hidden rows and candidate scores"]
```

Three implementation details matter.

- **Prefill can be larger than the ring.** If a chunk contains 4,096 rows, only its final 2,048 can remain available at completion. Skipping the earlier rows prevents two writes to the same ring index in one launch. The position used for the retained suffix still includes the skipped rows.
- **The start depends on the execution mode.** Prefill knows the committed start on the host. A fixed-count graph saves its initial device position. The pipelined graph has already advanced the device position when the draft commit runs. The commit recovers its start by subtracting the emitted count and masks rows outside that count.
- **A prefix snapshot is incomplete without the rings.** The single-slot target snapshot does not contain this new state. GB10-005 disables snapshot replay when this drafter is selected. Restoring only target state would silently reuse unrelated draft context. The benchmark reports zero cached prompt tokens.

The simpler alternative was to run DFlash2 on the entire generated prefix for each proposal. That would avoid incremental bookkeeping while repeatedly processing already committed context. The existing Qwen4 DFlash2 code had the required incremental update, so we extended its geometry and reused the target-side state transition.

## Computing seven predictions

The block contains one anchor and seven copies of the mask token. The mask ID in this checkpoint is 200056. Every input first uses Inkling's embedding lookup and the learned embedding normalization. For a vector $x$ and learned weight $g$, the operation implemented here is

$$
y_i = g_i x_i \left(\epsilon + \frac{1}{2304}\sum_{k=1}^{2304}x_k^2\right)^{-1/2}.
$$

The noise block runs through five layers. Its local dynamic convolution uses two neighboring positions and groups of 16 channels. Its attention has 32 query heads and eight key/value heads, each with 128 channels. Four query heads share each key head. The checkpoint specifies full rotary encoding with base 10,000. It also permits attention in both directions among the eight draft rows. The future rows contain mask-derived features, so this operation has no access to future target answers. Causal target verification is unchanged.

The shared implementation had assumed eight query heads per key head in the relevant kernel. Using that launch geometry for the Inco weights could address heads beyond the 32 that exist. The Rust loader validates the shape, and the kernel launches the number of query warps required by the checkpoint. The existing causal configuration stays available for Qwen4.

The final seven hidden rows are projected to token scores. Inkling physically allocates 201,024 columns to keep matrix products aligned. Only IDs below 200,058 are valid. The selection kernels therefore use the full physical stride to locate the next row and the shorter logical length to search candidates. These two quantities must stay independent.

## The candidate selector

Each output position first retains 16 high-scoring candidates. A learned correction then depends on the previously selected token. Let $z_{j,t}$ be the score of candidate $t$ at proposal position $j$, $h_j$ the 256-dimensional projected hidden row, and $P_u$ and $S_t$ the learned predecessor and successor vectors. For the previously selected ID $u$ the corrected score is

$$
s_{j,t}=30\,\tanh\left(\frac{z_{j,t}+S_t^\top(P_u\odot h_j)}{30}\right).
$$

The soft cap follows the addition. Applying it before the correction can change the ranking. Even a monotonic transformation of the final scores changes their softmax and therefore the confidence used to choose the next verification width.

```text
previous = anchor
for each of the seven draft positions
    candidates = top_16_valid_columns(logits[position])
    for token in candidates
        corrected[token] = score(position, previous, token)
    previous = argmax(corrected)
    proposal.append(previous)
    confidence.append(1 / sum(exp(corrected - max(corrected))))
```

The confidence is normalized over the candidate set. It is an estimate used by the scheduler. Only agreement with the target accepts a token. Computing all seven hidden rows together is compatible with a sequential walk over the selected IDs because that walk operates on just 112 candidate records.

## Diagnosing a draft that almost never worked

The first implementation used the raw target embedding matrix for the known input and all mask positions. That seemed consistent with the generic [DFlash reference](https://github.com/z-lab/dflash/blob/1a3834c3bcadca24a3b996ef102ec8dd957514a0/dflash/model.py). In Inkling the target's embedding interface includes the learned normalization described above. The [TensorFold implementation of the Inco extension](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/blob/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/tensorfold/patches/0018-mini-dflash2-drafter.patch#L1130) provided a concrete indication that the model boundary was wrong. A controlled rerun measured the effect.

| Development build | Raw lookup | Learned norm applied |
|---|---:|---:|
| Coding throughput, tokens/s | 35.18 | 118.12 |
| Accepted guesses on the coding test | 0/51 | 108/139 |
| Coding rounds | 126 | 19 |
| Accepted guesses across five extra questions | 1/216 | 281/446 |
| Target IDs matching sequential decoding | 399/399 | 399/399 |

The hardware and prompts were the same. The first row by itself cannot explain the cause. The acceptance counts identify a change in model behavior, while target agreement shows that the verifier continued to select the same answers. The two variants of the experiment are preserved in the [scientific record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/reference/02-experiment-log-and-numerical-results.md) with patches against the common revision.

A separate test captured one proposal after a fixed 45-token prompt. The first draft guess after the anchor still disagreed with the target. A single missed guess therefore offered little evidence about the implementation. We compared numerical intermediates instead.

1. All 18,432 elements of the eight normalized embedding rows matched an independent NumPy calculation after conversion to BF16.
2. The target features and the projected context were identical across the raw and corrected runs. This isolated the input change to the block being predicted.
3. Recalculating attention in FP32 from captured queries, keys and values gave a minimum cosine similarity of 0.999999986 across five layers. This comparison starts inside each layer and does not independently recompute the entire network.
4. Sorting the valid logits reproduced all 112 retained IDs and scores. The independent correction selected the same seven IDs. The largest absolute difference in selected probabilities was approximately $1.45\times10^{-6}$.

The [numerical replay](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/10-replay.py) uses memory-mapped BF16 tensors and recorded CUDA data. It does not import implementation code from either model repository.

## Correctness after the final token

A second defect appeared in an experiment that checked state after generation. Consider the common case in which one more output is required. Running a single target step is cheaper than verifying an entire block. That step still consumes an input. When the implementation took its ordinary sequential exit, the target advanced to position 69 and the draft stayed at 68. All previously returned token IDs could still be correct.

The fix routes such a step through `step_m1_taps` when speculation is active. The target still processes one input. The step also captures its features and commits them to the associated draft history. The scripted test path, adaptive path and fixed-width path all require that transition.

The [boundary fixture](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/09-state.sh) tests six prompt lengths, including 1,019, 2,041, 4,093 and 8,193. It combines each length with full acceptance, partial acceptance, zero acceptance and live proposals. It checks the output IDs, the two positions and four subsequent greedy steps. All 24 combinations passed. Fifty selected CUDA and CLI tests passed as well. Compute Sanitizer reported zero errors for memory and synchronization in a separate real-model run filtered to the DFlash2 kernels. These tests exercise the tested checkpoint and device. They cannot establish the result for every possible prefix.

## Measuring the gain

The release executable was built at engine commit `1d37473` from the same source tree for all three modes. I used an NVIDIA GB10 with driver 580.178.04. Each CLI process used a 39-token prompt asking for binary search, a 24-token warmup, a reset and a 128-token measurement. The run order was plain, DSpark, DFlash2 and then the reverse. This makes each pair symmetric in the sequence and reduces sensitivity to linear drift. Two measurements indicate repeatability on this fixture but do not determine a narrow confidence interval.

| Mode | First run | Second run | Mean tokens/s | Verification rounds |
|---|---:|---:|---:|---:|
| Plain | 48.51 | 47.59 | 48.05 | Sequential |
| DSpark | 107.57 | 105.58 | 106.575 | 25 |
| DFlash2 | 126.27 | 123.59 | 124.93 | 19 |

The CLI divides the number of outputs by elapsed generation time after subtracting the reported prompt processing time. Its first output comes from prefill. On this convention DFlash2 achieved $124.93/48.05=2.60$ times the plain rate. It improved over DSpark by 17.2%. [The release log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/13-release-cli.txt) also includes total throughput and acceptance on every run.

The HTTP experiment asks a different question. One user submits three distinct low-effort prompts, each repeated three times, to a fresh server. The clock starts at the first nonempty streamed delta and stops at the last. At 160 generated tokens it measures 159 intervals. Two independent launches per mode, ordered DSpark, DFlash2, DFlash2, DSpark, give 18 requests per mode. The pooled median is computed over the individual request rates.

| Metric | DSpark | DFlash2 |
|---|---:|---:|
| Code median, tokens/s | 65.55 | 72.40 |
| Prose median, tokens/s | 65.70 | 70.04 |
| Math median, tokens/s | 81.12 | 101.13 |
| Overall median, tokens/s | 66.03 | 72.40 |
| Median time to first delta, ms | 136.78 | 140.87 |
| Rounds across 18 requests | 1,137 | 846 |
| Mean elapsed verification time per round, ms | 35.90 | 42.73 |
| Visible tokens after the first per round | 2.517 | 3.383 |

All 36 outputs matched the digests of the plain control. Reported cached prompt tokens were zero. In the DFlash2 arm, 2,862 visible intervals divided by 846 rounds gives 3.383. Most of the proposal cost is included in the round time because the graph combines verification, state commit and the next proposal. The separately reported draft time measures initial proposal work. Interpreting it as the total cost of drafting would omit nearly all of that work.

The new proposer increased progress per round by 34.4% while increasing measured round cost by 19.0%. The observed median request throughput increased by 9.6%. A ratio of aggregate progress to aggregate latency and a median of individual rates generally differ. The [audit output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/15-check.txt) provides both the underlying sums and the per-request statistics. The difference between the CLI and HTTP gains is large enough that a single coding result would be misleading as a prediction for an interactive workload.

## Reproducing the implementation

The following commands assume both native checkpoints are already present and the compiler supports `sm_121a`. The explicit draft directory selects Inco. Omitting that argument uses the bundled DSpark when available. Adding `--no-draft` gives the sequential control.

```bash
cargo build --release --locked --no-default-features --features cuda \
  --bin lunatic-local --bin perf_inkling

target/release/perf_inkling --model /models/Inkling-2-Mini \
  --draft /models/Inkling-2-Mini-DFlash2 --tp 1 --ctx 32768 --verify-parity

target/release/lunatic-local serve /models/Inkling-2-Mini \
  --draft /models/Inkling-2-Mini-DFlash2 --tp 1 --slots 1 --ctx 32768 \
  --host 127.0.0.1 --port 18671
```

| Source in `lunatic-local` | Read this operation first |
|---|---|
| [CLI benchmark](file:///home/manuel/code/others/llms/lunatic-local/crates/cli/src/bin/perf_inkling.rs) | `run_cuda` sets up the reference runner and computes throughput. |
| [Engine loader](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/src/engine.rs) | `CudaEngine::open_auto` forwards the explicit draft directory to the single-GPU path. |
| [Inkling runner](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/src/runner.rs) | `InklingDraft`, `commit_df2_taps` and `pipelined_spec_round_body` connect the proposer to target state. |
| [Configuration](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/src/qwen4_config.rs) | `DFlash2Config::validate_inkling` checks feature locations, matrix geometry and vocabulary. |
| [Draft execution](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/src/qwen4_dflash2.rs) | `commit_context_batch` updates the rings. `propose_block8_batch_async` produces IDs and confidences. |
| [CUDA kernels](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/cu/qwen4_dflash2.cu) | `q4_df2_attn_ring`, `q4_df2_topk16_stage1` and `q4_df2_selector_walk` implement attention and selection. |

The [ticket index](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/index.md) links the scripts, intermediate failures, exact outputs and diary. Use implementation revision `1d37473` to inspect this experiment if later work changes the default draft projection.

## Later

- Measure individual graph nodes and the predicted value of each verification width. Acceptance alone gives no estimate of wasted target computation.
- Reduce draft-only vocabulary work after measuring how many successful guesses a smaller candidate set would remove.
- Compare public workloads at identical prompt boundaries. Client-side reasoning fields, stop rules and template choices affect that comparison.
- Include the private draft rings in prefix snapshots before attempting cross-request reuse. The present single-slot results do not measure that feature.
