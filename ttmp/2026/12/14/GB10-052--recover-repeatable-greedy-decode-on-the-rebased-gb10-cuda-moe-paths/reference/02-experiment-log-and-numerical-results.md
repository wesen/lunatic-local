---
Title: Experiment log and numerical results
Ticket: GB10-052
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
LastUpdated: 2026-12-14T16:17:22.134107238-05:00
WhatFor: ""
WhenToUse: ""
---

## D01. Distinguish drift across revisions from drift within a revision

On 2026-12-14 21:21 UTC run `python3 "$D/scripts/00-repeat.py" "$T50/scripts/05-compare.txt.gz" >"$D/scripts/00-original.txt"` from the workspace root. `D` and `T50` denote the respective ticket directories. The [reducer](../scripts/00-repeat.py) checks the uncompressed SHA-256, topology of the four fresh servers in each arm, request hashes, completion length, response digest including reasoning and finish status. See the [per-case results](../scripts/00-original.txt) and [original release comparison](../../GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/reference/02-experiment-log-and-numerical-results.md). Trials A1, B1, B2 and A2 are old, rebased, rebased and old, respectively. Each request uses temperature zero. The two controls share outputs only if all four measured properties match for the same request hash. A mismatch in a reasoning-only response does not imply a different answer after a longer generation.

| Checkpoint | A1 vs A2 | B1 vs B2 | A1 vs B1 | A2 vs B2 | Unique code / structured / prose responses among the three B1 repeats |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5 dense | 11/11 | 11/11 | 11/11 | 11/11 | 1 / 1 / 1 |
| Qwen3.6 MoE | 11/11 | 8/11 | 6/11 | 5/11 | 2 / 1 / 3 |
| Flint | 11/11 | 3/11 | 1/11 | 1/11 | 2 / 3 / 3 |

Qwen3.6 B1 and B2 first differ on code repeat 0 at visible character 203 and prose repeats 0 and 2 at characters 417 and 396. All nine timed Flint requests in every process were still in the reasoning channel after 128 tokens. Flint B1 and B2 match on arithmetic and two other responses. These differences were already present in a single server without changing input or build. They justify a dependency test independently of the upstream comparison.

## D02. Isolate the launch option and audit every scalar dispatch

Launch [01-isolate.sh](../scripts/01-isolate.sh) with `flint moe` from the Spark parent. For each model use `merge50/target/release`, `ctx=8192`, a single active slot, and the original GB10-011 launcher and inputs. Set `INK_NO_PDL` to 0,1,1,0 before starting each fresh server to balance linear drift. A value of 1 disables programmatic dependent launch (PDL) at `qsc_pdl_enabled`. The control preserves every instruction in the CUDA module and the math operations. The program's 11 responses per process let us compare both between servers and within each server. The measurements of interest are repeat agreement, agreement with the pre-rebase server and the time cost of serialization. The marker issue has its own control in [GB10-051](../../GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/reference/02-experiment-log-and-numerical-results.md).

Upstream `8fb9bc8` added `lf_pdl_launch` to `fl_res_add_rmsnorm_q8`. This producer stores the normalized BF16 activation used by `QscLinear::launch_prequant_ex`. `QscLinear` chooses between four rows per block and one row per block. The latter is selected for at most four input tokens, at most 512 output rows and at least 1,024 input columns when the existing fast router setting is enabled. Qwen3.6 has 40 F32 router matrices of 256 by 2,048 per [the checkpoint inventory](../../../13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/reference/02-experiment-log-and-numerical-results.md). All six scalar variants can be launched with a programmatic dependency when M ≤ 4. Only the four-row F32 and BF16 implementations waited before reading `a.x`. The missing waits occur at `qsc_gemv_f32_1r_m4`, `qsc_gemv_bf16_1r_m4`, `qsc_gemv_f16_1r_m4` and `qsc_gemv_f16_m4`. The first two conditions alone establish an ordering defect in the kernel contract. Whether this defect explains the observed divergence requires an intervention.

The [CUDA Programming Guide on dependent launch](https://docs.nvidia.com/cuda/cuda-programming-guide/04-special-topics/programmatic-dependent-launch.html) specifies that a dependent kernel must synchronize before relying on producer writes. A trigger allows earlier scheduling. Data visibility requires the wait. The minimal intervention is to use the existing `lf_pdl_wait()` before activation reads in those four functions, retaining the implicit launch trigger on return. Disabling PDL for every QSC consumer also prevents the overlap but changes many kernels simultaneously.

## D03. Construct an exact dependency experiment

At 21:22:35 and 21:23 UTC build [02-probe.cu](../scripts/02-probe.cu) and [02-graph.cu](../scripts/02-graph.cu) separately with `/usr/local/cuda/bin/nvcc -arch=sm_121a -std=c++17 -c` into `.external` below scripts. CUDA 13.0.88 accepted the runtime launch attribute, trigger, wait and graph capture calls. The [receipt](../scripts/02-probes.txt) records the source and object hashes. These are compile checks.

Stage `order52` from `git archive 0e1fd35 Cargo.toml Cargo.lock README.md crates` with the full commit in `.probe-root`. Overlay only `crates/cuda/cu/qsc_gemv.cu` and `crates/cuda/tests/qsc_parity.rs`. Build [02-depend.cu](../scripts/02-depend.cu) once against the original `merge50` source and once against the repair using [02-compile.sh](../scripts/02-compile.sh). Reuse the same generated lookup header in each compilation. From the Spark parent run `bash order52/$D/scripts/02-check.sh`. Its input is a captured graph which fills each activation vector with ones after signaling the consumer, then launches one of the six scalar GEMVs. All weights equal one. The previous input was zero. The exact answer at every row is 2,048 in FP32 because all products and partial sums are small exactly representable integers. A zero indicates a stale full input and an intermediate result can detect a partial write.

Check both endpoints M=1,4 of the permitted launch range, both launch attributes and both an immediate and deliberately delayed producer. The delay repeats the repository's `__nanosleep(64)` instruction once per input column, magnifying the window for overlap. Its duration is not a timing metric. The serialized arm must always be exact. An unsafe consumer may still get lucky with a particular schedule. The [release check](../scripts/03-verify.sh) uses the real CUDA producer and all M from 1 through 4 in the Rust test, then reuses D02 against the corrected binary. This ordering separates a synthetic demonstration from a production regression.
