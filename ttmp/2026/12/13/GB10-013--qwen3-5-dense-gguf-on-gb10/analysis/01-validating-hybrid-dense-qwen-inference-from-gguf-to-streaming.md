---
Title: Validating hybrid dense Qwen inference from GGUF to streaming
Ticket: GB10-013
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen35.rs
      Note: Direct measurement API
    - Path: repo://crates/cuda/cu/qsc_gemv.cu
      Note: Bound and refine the tied Q6_K projection
    - Path: repo://crates/cuda/src/qsc_cuda.rs
      Note: Dispatch the repacked greedy output head
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Qwen CUDA prefill and generation
ExternalSources: []
Summary: Validate the 4B dense hybrid on the same Spark, quantify representative operations and distinguish shared CUDA behavior from model-specific work.
LastUpdated: 2026-12-13T21:58:21.167445621-05:00
WhatFor: ""
WhenToUse: ""
---

# Where the time goes in Qwen3.5-4B decoding on DGX Spark

> [!summary]
> On one GB10, a pinned Qwen3.5-4B Q4_K_M file produced a median 72.33 tokens/s during streamed generation in lunatic-local and 62.31 in llama.cpp. The independent prompt tests favored llama.cpp. Turning off the existing screened vocabulary projection reduced native generation from 71.72 to 68.54 tokens/s in a separate controlled test. The omitted weight bytes explain much of the size of that difference.

A dense model uses the same feed-forward matrices at each token position. Qwen3.5-4B combines those matrices with two types of sequence state. In this checkpoint 24 of 32 layers maintain recurrent state and eight use full attention. The token embedding contains 248,320 rows, each of width 2,560. The output projection shares those weights. Even on a small model the vocabulary therefore makes a substantial contribution to the bytes needed for generation.

This study concerns a single active user, one NVIDIA GB10, one CUDA rank, FP16 key and value storage, 8,192 context positions and ordinary greedy generation without a drafter. The [Unsloth Q4_K_M checkpoint](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523) has SHA-256 `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4`. The same GGUF file was available to both engines. Generation and prompt processing use distinct clocks, and the streaming client supplies a third observation of request latency.

## Getting the model into the CUDA worker

The first launch built a 2,730,622,976-byte `.qsc` cache with 426 tensors in 7.7 seconds. All seven initial probes then failed at `output.weight`. A GGUF model with tied embeddings can legitimately omit that tensor. The source model configuration already selected `token_embd.weight` for output. The CUDA loader needed to use the same choice when obtaining the quantized projection. [[PROJECT REPORT - GB10-014 - Loading Qwen3.5 tied embeddings as a quantized CUDA output projection|The tied embedding report]] covers the failing fixture and `a9b2bdd`. No checkpoint bytes had to change.

The `info` estimate for this model and context was 2.54 GiB of weights, 0.25 GiB of attention storage, 0.05 GiB of state and 0.48 GiB of fixed costs. The first successful service tests followed a direct load, numerical controls and a retrieval probe. Reusing the same sidecar across launches keeps first-time conversion out of steady generation.

Once loaded, `Qwen35Cuda::prefill` processes input chunks with the model's recurrent and attention layers. Prompt processing can reuse the same matrix across multiple input rows. Ordinary generation then processes a single new token at a time. For a greedy response only the identity of the greatest output score is required. A positive-temperature request needs a distribution of scores. This distinction determines which work can be omitted.

```mermaid
flowchart TD
  A["GGUF and lossless sidecar"] --> B["Token embedding and tied output projection"]
  B --> C["Process prompt chunks"]
  C --> D["Recurrent state and attention keys and values"]
  D --> E["One generated input"]
  E --> F["Normalized hidden row"]
  F --> G["Greedy screened argmax"]
  F --> H["Full logits for sampling"]
  G --> I["Next token"]
  H --> I
  I --> E
```

## Comparing user-visible speed

Each server ran the same client on loopback. Code, structured data and prose were rotated through three orders. Each request generated 128 tokens. The median of the nine rates gives the pooled median, with each request receiving equal weight. The first event is the first nonempty text or reasoning delta observed by the client. The whole-request measurement includes the prompt and the end of the stream.

| Median | lunatic-local | llama.cpp |
|---|---:|---:|
| Code generation, tokens/s | 72.109 | 62.382 |
| Structured generation, tokens/s | 72.507 | 62.119 |
| Prose generation, tokens/s | 72.326 | 62.098 |
| All nine generation rates, tokens/s | 72.326 | 62.306 |
| Output divided by complete time, tokens/s | 71.296 | 61.213 |
| First nonempty event, ms | 38.830 | 50.828 |

The native generation median was 16.08 percent higher. All nine responses on each engine reached the budget. Repeats within each engine were stable. The structured response agreed across both engines. Code and prose differed. The messages and reported prompt lengths agreed, but the test did not establish an identical rendered token sequence across implementations. The comparison supports a speed claim for this set of messages with the same file. It leaves differences in input rendering and numerical choices visible.

For context, a [public GB10 result on NVIDIA's developer forum](https://forums.developer.nvidia.com/t/qwen-3-5-slm-on-dgx-gb10/362202/7) reported 20.17 ± 0.11 tokens/s for the 4B model in FP16 at concurrency one. A [Spark leaderboard](https://dgx-spark.ai/leaderboard) also reports aggregate and per-user columns separately. The observed 1K row showed 152.5 aggregate output tokens/s and 19.1 per user with 8.6 G of model storage. Precision and concurrent load explain why neither number is an appropriate denominator here.

## Direct measurements

The native `perf_qwen35` executable generates after its timed prefill. `llama-bench` at revision `afe77e18` measures prompt processing and a separate generation phase without that preceding input. Flash attention was requested on the comparison executable. The table uses the median of two native observations and the median of five comparison observations.

| Direct operation | Native tokens/s | llama.cpp tokens/s |
|---|---:|---:|
| Process 512 tokens | 4,974.10 | 5,279.73 |
| Process 4,096 tokens | 4,868.70 | 5,299.93 |
| Generate 128 after 512 | 72.395 | — |
| Generate 128 after 4,096 | 68.690 | — |
| Independent 128-token generation | — | 63.598 |

The prompt result favors the comparison runtime at both lengths. The difference between 72.395 and 68.690 is within the native unchanged architecture at two input lengths. Longer context increases the attention history to read. A kernel attribution would require a trace for each length. The [direct data](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/05-summary.txt) retain all observations and the reference means and deviations.

## Computing the cost of a tied vocabulary

The tied tensor is Q6_K even though the model's file-level designation is Q4_K_M. Each block represents 256 weights with 192 code bytes and 18 metadata bytes. The matrix contains $248{,}320 \times 2{,}560 / 256 = 2{,}483{,}200$ blocks and occupies 521,472,000 bytes. Reading this entire matrix once for each generated token is expensive.

The project already includes a planar representation called Q6KP. `QscLinear::enable_q6kp_screen` in `crates/cuda/src/qsc_cuda.rs` repacks the codes once. The high four bits of each weight occupy 128 bytes per block. The remaining two bits occupy 64 bytes. The metadata remains available to both operations.

For an unsigned six-bit code written as $4h+l$, the omitted part $l$ is between zero and three. Replacing it with the midpoint 1.5 gives a maximum code error of 1.5. In the centered Q6_K representation the estimated value is proportional to $4h-30.5$. For an input group with elements $x_j$ and group scale $d$, the absolute dot-product error from omitting those low bits is at most $1.5|d|\sum_j |x_j|$ in real arithmetic. The existing implementation includes extra floating-point margin. The GPU builds a center score and an upper and lower bound for each possible output row.

```text
compute group sums of absolute input values
for each vocabulary row
    read upper codes and quantization parameters
    form the center score and bounds
threshold = max(greatest lower bound, exact score of the best center)
for each row whose upper bound reaches the threshold
    read both planes and evaluate its exact quantized score
choose the best exact result with the existing tie rule
```

An exact score from one candidate gives a lower bound on the global maximum. A row whose upper bound is smaller cannot win. The corresponding functions in `crates/cuda/cu/qsc_gemv.cu` are `qsc_q6kp_xmeta`, `qsc_q6kp_screen_m1`, `qsc_q6kp_seed`, `qsc_q6kp_rescore` and `qsc_q6kp_finalize`. The quantization parity suite exercises one and three rows separately. The screening rule preserves a winner. It cannot supply every logit required by a sampling API.

## Measuring the existing optimization

The [toggle experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/05-screen.sh) uses one release binary. It runs screened, full, full, screened by setting `LUNATIC_NO_Q6KP` on each process. With a 512-token prompt and 128 generated tokens, the two full evaluations reached 68.49 and 68.59 tokens/s. Screening reached 71.61 and 71.82. The ratio of medians is 1.0463. The test records rates and does not capture the four complete ID sequences.

The high-plane scan omits 158,924,800 bytes before rescoring. At the [separately measured streaming rate](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/07-results.txt) of 235.77 GB/s, that amount takes 0.674 ms. The measured saving was $1000/68.54 - 1000/71.715 = 0.646$ ms per generated token. The [calculation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/06-head-cost.py) uses the actual tensor dimensions. Bound output, rescoring and cache behavior make this a scale estimate. A hardware counter would be needed to measure physical traffic.

## Correctness and future work

The original service sometimes repeated a sampled word to the cap. [[PROJECT REPORT - GB10-019 - How a CUDA graph replay selected the wrong Qwen logits|The graph replay correction]] recovered the intended score row and reproduced a 15-token response twice. Its release measured 72.299 greedy tokens/s on the same nine requests. [[PROJECT REPORT - GB10-021 - Restoring a Qwen conversation at a stable prefill boundary|The conversation checkpoint study]] then reduced the full follow-up time from 1,603 to 295 ms. The earlier strict JSON request still yielded a fenced object. The [complete record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/reference/02-experiment-log-and-numerical-results.md) keeps the initial failures and subsequent tests separate.

### Later

- Profile prompt processing at both lengths before selecting a new matrix kernel. This is where the same-file comparison shows a deficit.
- Keep a strict JSON test and a separate check of rendered input IDs. Output equivalence needs both the template and the sampler.
- Reevaluate the bound on a different quantization only after deriving the error from that format's code layout. The midpoint calculation here is specific to two omitted bits.
