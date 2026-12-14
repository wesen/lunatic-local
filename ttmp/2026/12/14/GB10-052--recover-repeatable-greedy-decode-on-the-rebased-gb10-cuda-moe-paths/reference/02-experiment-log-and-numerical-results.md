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

## D04. Test serialization with identical binaries

On 2026-12-14 at 21:49:08–21:53:12 UTC, Spark parent, run `bash repo/$D/scripts/01-isolate.sh flint moe` using [the command wrapper](../scripts/01-isolate.sh). The factors held fixed include 8,192-token context, one slot, disabled speculation and the same 11-request sequence. Only `INK_NO_PDL` changes, in order 0, 1, 1, 0. Before completion I copied a [partial capture](../scripts/01-inflight.txt.gz) and used `sed '/^TRIAL moe 1/,$d'` to derive the [completed Flint trials](../scripts/01-flint.txt) and the [preliminary result](../scripts/01-flint-summary.txt). Use the [finished capture](../scripts/01-isolate.txt.gz) for all comparisons. In this ticket's scripts directory run `python3 00-repeat.py ../../GB10-050--*/scripts/05-compare.txt.gz 01-isolate.txt.gz >01-summary.txt`. The [combined analysis](../scripts/01-summary.txt) checks all 88 responses against both release controls.

| Family | Default repeats | Serialized repeats | Default | Serialized | Serialized vs old50 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Flint | 2/11 | 11/11 | 118.182516 | 111.644933 | 1/11 |
| Qwen3.6 | 7/11 | 11/11 | 74.452016 | 74.423514 | 8/11 |

Rates are the mean of two medians of nine 128-token streams. Serialization cost 5.531768% and 0.038283% respectively in this run. The unstable arm can execute different work, so these values are diagnostic only. All four Flint processes produced an arithmetic answer of 408 with 57 characters of reasoning and 20 completion tokens. That fixture alone missed the problem. The Qwen3.6 differences from the old version under serialization occur on the three prose requests. Output repeatability within one build and numerical equivalence to the earlier release are separate properties. We need to check the new waits against the serialized path first, then test precision and scheduling choices to explain any repeatable differences across versions.

The [build log](../scripts/02-compile.txt.gz) from 21:43:52–21:45:21 UTC contains both versions of the delayed-write graph probe and the `order52` release server. Build with `bash order52/$D/scripts/02-compile.sh` using the isolated tree plus the four waits. Compare M=1 and M=4, immediate and delayed writes, serialized and overlapping launches, one and four rows per block, F16/BF16/F32 weights. The K dimension is 2,048, so a deterministic all-ones input has exact dot product 2,048. The artificial 2,048-iteration delay is a stress control for scheduling. The zero-delay run checks sensitivity to this choice. No rate is inferred from that delay.

## D05. Measure the dependency defect with an exact dot product

On 2026-12-14 at 21:55:54 UTC run `bash order52/$D/scripts/02-check.sh` on the Spark. The [result](../scripts/02-check.txt) covers 48 combinations per build and 30,720 FP32 output words per build. Run `python3 02-summarize.py 02-check.txt >02-summary.txt` in the ticket scripts directory. The first reducer expected a final newline in the old-arm substring, but splitting at `\nCORRECTED\n` consumed that separator. I changed it to check an exact line in `splitlines()`. [The summary](../scripts/02-summary.txt) checks all case dimensions, raw totals and serialized-mode correctness.

| Launch | Producer delay | Words per build | Old wrong | Corrected wrong |
| --- | ---: | ---: | ---: | ---: |
| Serial | 0 | 7,680 | 0 | 0 |
| Serial | 2,048 iterations | 7,680 | 0 | 0 |
| PDL | 0 | 7,680 | 827 | 0 |
| PDL | 2,048 iterations | 7,680 | 5,120 | 0 |

Without delay the one-row paths returned 158 incorrect F32, 245 BF16 and 424 F16 words. Example F32 result 1,792 in place of 2,048. Every erroneous delayed word was zero. The failing paths were the three one-row symbols and the regular F16 symbol, each 1,280/1,280 wrong with the delay. The existing wait in the other two symbols protected them. Total 5,947 wrong before, zero after. All-ones inputs permit an exact equality test. These are conditional stress counts. They do not estimate the probability of a real router error. In the real model the normalization producer signals at the end of its computation. The synthetic producer deliberately signals early to force the overlap allowed by the mechanism.

## D06. Correct the actual readers and compare against the serialized reference

Commit `7459eb31bb8d1874dcb0c3b69ad54fc042259e00` inserts `lf_pdl_wait()` in `qsc_gemv_f32_1r_m4`, `qsc_gemv_bf16_1r_m4`, `qsc_gemv_f16_1r_m4` and `qsc_gemv_f16_m4`. The upstream kernels already use the same helper in `qsc_gemv_f32_m4` and `qsc_gemv_bf16_m4`. A new Rust test captures the real `fl_res_add_rmsnorm_q8` and six consumer symbols in pairs, for every M from one through four. With epsilon zero and unit input, scales and weights, the RMSNorm output is exactly one. Check all 15,360 results (6 × 256 × (1+2+3+4)) against 2,048. `DeviceBuffer::zero` in `runtime.rs` explicitly synchronizes its default stream before graph capture. The new waits compile to `griddepcontrol.wait` on the supported hardware. No independent synchronization policy was added.

At 21:55:55–21:59:59 UTC from the Spark experiment parent run `bash order52/$D/scripts/03-verify.sh`. [All 17 tests](../scripts/03-verify.txt.gz) in `qsc_parity` passed. The same log contains eight new servers using [the original ordering](../scripts/01-isolate.sh). The binary includes `0e1fd35` and just the two changed files in `7459eb3`, verified by SHA-256. This isolates launch behavior from the Qwen3 prompt change. Locally from the ticket scripts directory run

```sh
python3 00-repeat.py ../../GB10-050--*/scripts/05-compare.txt.gz 01-isolate.txt.gz 03-verify.txt.gz >03-report.txt
python3 03-compare.py 01-isolate.txt.gz 03-verify.txt.gz >03-summary.txt
```

[Every repeat and within-pair check](../scripts/03-report.txt) on the corrected binary passed. [The cross-check](../scripts/03-summary.txt) requires an identical input hash for each comparison. Against the original serialized run, 88 of 88 corrected responses matched on digest, completion count, reasoning character count and finish reason. The parser was first checked by supplying the original file twice. It measured identical serial rates in both inputs. Timing below is the arithmetic mean of the two within-server median rates across the nine timed records in each server.

| Model | Old serial | New serial | New PDL | PDL vs new serial | First and last pair |
| --- | ---: | ---: | ---: | ---: | --- |
| Flint | 111.644933 | 111.633121 | 117.431598 | +5.194226% | +4.910573%, +5.483845% |
| Qwen3.6 | 74.423514 | 73.477300 | 73.958467 | +0.654851% | +0.707508%, +0.602151% |

Qwen3.6 showed −0.624866% relative to the earlier serial run, so the small speed difference is sensitive to the reference. The correctness observation replicated on all four processes per model. This warrants retaining PDL with the explicit waits. It does not establish agreement with the older release. To test the latter, [05-arithmetic.sh](../scripts/05-arithmetic.sh) restores the previous NVFP4 dense arithmetic through the new `LUNATIC_NVFP4_HMMA` switch, in both orders. [04-precision.sh](../scripts/04-precision.sh) repeats the older prefill tests with the new waits.
