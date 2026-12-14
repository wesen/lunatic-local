---
Title: Experiment log and numerical results
Ticket: GB10-046
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Chronological test inputs, raw artifacts, controls, numerical results and limits."
LastUpdated: 2026-12-14T13:39:55.833247763-05:00
WhatFor: ""
WhenToUse: ""
---

## C01. Determine what a separate evaluation can establish

The model is [Inkling-2-Mini, revision ed40e7da](https://huggingface.co/thinkingmachines/Inkling-2-Mini/tree/ed40e7da625f594fc9c4990f5f66be24873c22d7). Its CUDA server can load the native checkpoint, stored in one safetensors shard. The Rust scalar implementation in `crates/model/src/inkling.rs` accepts a different arrangement of GGUF weights. Using it directly would add a conversion and a different storage contract. We want a separate evaluation of the **same native weights**. Holding the original serialized experts fixed is essential. This does not recover the original training weights before quantization.

Set `D=ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic`. From the parent of the Spark scratch clone run `bash repo/$D/scripts/00-source.sh >gb46-source.log 2>&1` and `bash repo/$D/scripts/00-torch.sh >gb46-torch.log 2>&1` in tmux. At 18:40:18 UTC the [manifest](../scripts/00-source.txt) found torch 2.14.0, Transformers 5.23.0, safetensors 0.8.0 and vLLM 0.1.dev25855+g7cb5dae22.cu130 in the pinned ARM64 image. At 18:41:13 the [implementation probe](../scripts/00-torch.txt) read 1,244 tensors and converted E4M3 byte 56 to 1.0. It then failed with `ValueError` because `AutoConfig` does not recognize `inkling2_loop`. The standard Inkling2 configuration in this image does not implement the loop. The failure is retained. No untrusted Python from the checkpoint runs. The extraction in that same script can reproduce the ignored inspected sources without the network. The transfer of the directory succeeded, although the local helper’s trailing `wc` on a directory reported an error. The file hashes are in the log.

The algebra follows three sources checked against one another.

- `crates/model/src/inkling.rs` provides the scalar depth mix, gated controllers, attention, routing and schedule. The GGUF gate and up projections are consecutive halves. Native `w13` rows alternate gate then up. This difference is resolved in the weight format.
- `crates/cuda/src/weights.rs` around 1210–1450 and `crates/cuda/cu/inkling2_{attn,moe_sm120}.cu` specify the original on-disk layouts and conventions for the two quantizers. Static short-convolution taps read oldest to newest. For the global KV convolutions both the static contribution and projected contribution use lag zero for the newest input.
- `vllm/models/inkling2/nvidia` in the pinned image has `loop.py` for the cross-pass state, `ops/attn_res.py` for normalized values, `ops/sconv.py` for the lag definition, `ops/attention.py` for gate and sink, `ops/moe.py` for normalized sigmoid weights, `ops/activation.py` for SiTU and `ops/{nvfp4,mxfp8}.py` for the activation quantizers. The Spark Humming path in `ops/moe_humming.py` consumes quantized inputs. The independent script imports none of those implementations.

## C02. Probe tensor reading and independent arithmetic

At 19:07:51–19:07:54 UTC, `bash repo/$D/scripts/01-math.sh cpu` ran the [scope probe](../scripts/01-probe.py) in a network-disabled, CPU-only container. [All checks](../scripts/01-cpu.txt) passed including stable ranking, float8 casts, matrix multiplication, padding and reductions. Runtime and model mounts are read-only. The exact example input comes from GB10-045 with SHA-256 `bc74fb36e830f0948b50e8f63d220dc88a2f810d313d86d068917b843a18d724`. Prompt lengths are code 53, math 44, prose 54. Each has two 160-token histories. At layers 0–19 the FP4 storage uses two E2M1 values per byte, E4M3 scales for every sixteen and a global factor for each expert and projection. In the sampled gate/up projections the denominator was 2,688. At 20–23 the MXFP8 storage uses E4M3 codes with one unsigned biased exponent per 32.

The local `python3` probe found torch 2.11.0+cu130 and safetensors 0.4.5, and round-tripped 1.0 through E4M3. Execute `python3 "$D/scripts/02-test.py" >"$D/scripts/02-test.txt"`. One initial synthetic test represented 1/2,048 as a standalone E4M3 value. It rounded to zero. I corrected that test fixture by using a mantissa of 1 and stored exponent 116, giving 2 raised to −11. The [result](../scripts/02-test.txt) at 19:11:31 passed the FP4 ties, scale placement, reversed convolution order, normalized depth cancellation and expert grouping checks. The two synthetic outputs were 0.6903916001 and 4.21875. Five separately shaped synthetic layers exercised prelude, global attention, two recurrent visits and coda. The convolution comparison permits four FP32 epsilons for the scale, multiply and inverse scaling. These synthetic checks verify tensor handling. They do not validate real model predictions.

## C03. Register the four arithmetic conditions

In a tmux session after GB10-039, run `bash repo/$D/scripts/01-math.sh all fp32 aq bf both >gb46-math.log 2>&1`. The [launcher](../scripts/01-math.sh) first repeats the small probe on the GPU. The [math script](../scripts/02-math.py) then forces all six histories. The unpadded output vocabulary has 200,058 elements. The final token of the input label sequence is omitted, so the longest sequence is 213 inputs. Every position is below both 1,024 and 8,192. Right padding cannot enter an earlier causal row. The first score uses the final prompt position. At each first disputed position the program also reports the expert IDs, activation summaries and a partial residual sample at each of the 48 layer visits. Every matrix product uses torch's highest FP32 setting.

| Mode | Round selected layer boundaries to BF16 | Round expert inputs to NVFP4 or MXFP8 |
|---|---|---|
| fp32 | no | no |
| aq | no | yes |
| bf | yes | no |
| both | yes | yes |

The BF16 setting rounds normalized inputs, projections, controller reductions, attention inputs and sublayer outputs at the boundaries specified by the program. The activation option uses two E4M3 scales for each NVFP4 block, choosing the smaller absolute reconstruction error, and a per-32 power-of-two scale for MXFP8. There is no extra FP8 weight or cache conversion in any condition. This design estimates sensitivity to each change in the same eager evaluation. Different reduction orders, intermediate casts and fused instructions mean that `both` is not a bit-exact simulator of either implementation. Use model agreement, teacher-forced probability differences and the size of the reference margin as diagnostics. Reserve answer correctness for GB10-047.

The math run shares time with **CPU compilation and artifact transfer** under GB10-040. Its performance is deliberately excluded. The NInfer GPU launch waits for session `gb46-math`. No GPU timing run was submitted alongside this experiment. The executable files remain under their own ticket directories.

## C04. Compute 3,840 conditional predictions

On 2026-12-14 from 19:20:37 to 19:22:10 UTC, `gb46-math` returned zero. The [complete compressed log](../scripts/02-all.txt.gz) decodes to SHA-256 `34968f5361f66f01f056b01894971ad1d06e1be070f2165ffb1c32011020af00`. The GPU probe passed. Torch reported peak allocated bytes 2,909,322,752 in FP32, 2,909,810,176 by aq and 2,909,977,088 by bf and both. These are cumulative allocator high-water measurements. They exclude the CPU mapping, driver and earlier processes. The run used the default position-specific attention code from `02-math.py`. Six examples × 160 scores × four modes produced 3,840 output rows. At each pass the log includes 48 layer summaries and 144 traces at the first disputed positions.

From the ticket scripts directory run `python3 03-reduce.py 02-all.txt.gz >03-summary.txt`. The [reducer](../scripts/03-reduce.py) checks every archived label, the native forced prediction, finite ordering of the leading two values and the layer schedule. The shared prompt plus continuation contributes a duplicate up to and including the first conditional distribution that produced different tokens. Thus code has 51 duplicates, math 5 and prose 44. Within each mode all 100 pairs returned identical best token and top-two margin, maximum gap difference exactly zero. Keep one copy per history, leaving 860. The denominator describes prefixes across three prompts. Treating it as 860 independent model-quality samples would be incorrect.

## C05. Score candidates against each precision setting

The [joined counts](../scripts/03-summary.txt) use vLLM's full-sequence prompt log probabilities from GB10-045. This operation is called PF in the table. The native columns come from the ordinary one-row forced path with descriptor mask 15 or 0. The first row of each sequence is the prefill prediction. Increasing the reference precision does not recover weights lost before the checkpoint was written.

| Reference | Native 15 | Native 0 | PF | 102 disputed prefixes won by native 15 / PF / neither |
|---|---:|---:|---:|---:|
| FP32 | 752 | 753 | 827 | 9 / 84 / 9 |
| aq | 756 | 760 | 820 | 12 / 76 / 14 |
| bf | 754 | 755 | 831 | 9 / 86 / 7 |
| both | 757 | 751 | 822 | 15 / 80 / 7 |

For the FP32 ranking the default native choice lost on 108 histories. On those rows the **reference winner minus reference second place** averaged 0.6614812570 nats with maximum 3.4957790412. For PF, 33 losses averaged 0.1926652157 and peaked at 0.6240272522. This margin is a lower bound on the reference log-probability cost of choosing the wrong token. On the original 480 speculative-token histories only, the full FP32 reference matched that vLLM output 462 times and the native forced output 431 times. Among the 47 contested rows the choices received 37 and 6 wins, respectively, plus four third winners. The actual mean log-probability cost of their proposed tokens on those 47 rows was 0.0728622193 and 0.7580026382 nats. This second calculation uses candidate log probabilities.

The first disagreement in each original output would have selected native twice. The full result reversed that impression. The independent BF setting alone changed 13 of 860 FP32 winners. Rounding expert inputs alone changed 32 and combining them changed 37. On the math diagnostic row the latter changed at least one expert in 19 of 48 visits even though 363 of 384 selected memberships were shared. These data justify operator-level investigation [under GB10-048](../../GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/reference/02-experiment-log-and-numerical-results.md). A defect has not yet been inferred from the agreement scores. GB10-047 evaluates answer correctness. The direct single-row server comparison will be recorded separately from PF.

## C06. Evaluate the last-row predictions on both input histories

The [ordinary worker run](../../GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/02-ordinary.txt.gz) completed at 20:43:45 UTC. From the ticket scripts directory run `python3 03-reduce.py 02-all.txt.gz ../../GB10-045--*/scripts/02-ordinary.txt.gz >03-live.txt`. [This reduction](../scripts/03-live.txt) checked 100 duplicate rows under four reference policies. No winner or gap changed. Across 860 unique inputs the ordinary worker won 823, 817, 829 and 818 top-1 comparisons under fp32, aq, bf and both. On the 103 disagreements with the uncorrected native default the FP32 calculation chose 83 vLLM, 12 native and eight other IDs. Where the last row missed, the mean reference margin was 0.2134795865 and the maximum 0.5529480577 nats.

The [corrected comparison](../../GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/scripts/05-live.txt) reports 816, 820, 821 and 814 for default native and 828, 824, 833 and 829 for native with all four optional conversions disabled. These are the same original histories. The scope of the independent calculation is the short-input path. Current evidence separates a specific implementation error from sensitivity to remaining rounding operations.
