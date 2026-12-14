---
Title: Experiment log and numerical results
Ticket: GB10-022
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
LastUpdated: 2026-12-13T22:58:10.332344411-05:00
WhatFor: ""
WhenToUse: ""
---

# Replaying published Qwen4 workloads on the GB10

## N01 · 2026-12-14 03:59–04:26 UTC · Pin source and identify the inputs

The [single-Spark release table](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md) quotes C=1 structured JSONL 251.3 tokens/s over 32 complete intervals. Its wave contains 8,191 committed decode tokens and takes 32.72 s, or 250.3362 tokens/s over the full request using the rounded time. The 75-request corpus row gives 723,902 decode tokens over 5,046.15 s, 143.5 tokens/s at C=1. The 1,672.1 number uses C=32. It is outside this comparison. The [authors' definitions](https://github.com/Neroued/ninfer/blob/master/docs/performance/methodology.md) describe the separate clocks.

Run [00-source.sh](../scripts/00-source.sh) in the ticket's scripts directory to inspect the repository. [Source snapshot](../scripts/00-source.txt) records the initial tip `dc60e8e94c3562386389b3ded024223e7000ffd1`. The reported GB10 binary used `c64a4600f9603ab41c2455845907d754b33c495b`. [02-revision.sh](../scripts/02-revision.sh) fetches history when that object is unavailable. [The revision check](../scripts/02-revision.txt) records no changes between those commits to tools/bench or examples/cli. The public tree uses Apache-2.0. No external benchmark program executes on the measurement host.

The initial manifest check on the tip stopped at the [structured JSONL file](../scripts/01-stale.txt). Its recorded SHA-256 starts `7ef63d6a`, which `git -C /home/manuel/code/others/llms/ninfer show b2514a7^:examples/cli/messages/scenario_structured_jsonl.json | sha256sum` reproduces. The benchmark reads the file at the tested revision, with SHA-256 `2cf0c34853c8fe66851c2aabf57e8e3fa8e8c197b0c6c8305dac589e09900d2b`. [01-inputs.py](../scripts/01-inputs.py) pins that digest explicitly, records the stale one and checks the warm-up separately. Use `python3 01-inputs.py` from scripts to regenerate `inputs.json`. [Inputs and schedule](../scripts/01-inputs.txt) give the source hashes, CPython version, 20,392-byte output SHA-256 `394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51` and complete send order. The generated file is ignored so the durable copy of the public prompts resides with the authors.

We parse constant assignments through Python's AST and literal evaluation. Three AIME 2026 problems with thinking and twelve scenario fixtures without thinking each occur with five seeds. Construct the Cartesian product in the source order, then shuffle the indices with seed 20260811. The separate saturation point uses seed 7632647173703958409. Compare the model hashes in GB10-011 for the RadixArk native NVFP4 target and native DFlash2 inputs. The published deployment uses its own packed format, optimized Q4 draft head and device PLE on driver 615.71.09 and CUDA 13.4. Ours uses CUDA 13.0 with driver 580.178.04. Sharing fixture and seed does not imply identical model arithmetic, RNG stream, completion length or hardware load.

## N02 · 04:45–04:47 UTC · Validate the local client and clocks

Run `for s in smoke scenarios saturation corpus; do python3 03-run.py 0 "$s" greedy; done` to get [the dry run](../scripts/03-dry.txt). Each case/seed pair is unique, with 15 thinking jobs among the 75. The server answers `GET /v1/models`. The program checks the advertised context, warms on `text_smoke_zh` once, starts a monotonic clock, sends non-streaming loopback requests in order, checks for zero reported cached tokens and counts completion tokens minus one per response. The outer makespan includes client bookkeeping between requests. The independent reducer also sums client response times. Short and saturation tests use a 16,384-position context. The corpus uses 131,072 to permit 65,536-token answers. No concurrent benchmark jobs are admitted by our test queue.

For N02–N04, from the GB10-002 experiment root, set `a=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts` and `b=repo/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts`. Copy the matching shared scripts and generated inputs first. Run `bash "$a/08-serve.sh" routed/target/release q4 df2 16384 1 --client "$b/03-run.py" smoke greedy`, then replace `smoke` by `saturation` and `scenarios` on separate launches. The original release SHA-256 is `fc30cf2dd90cc198d95069a0f867c8d2596d47f5366567c57ffc164327efc613`. This control predates the seeded CUDA verifier and presence penalty. [Initial probe](../scripts/04-smoke.txt) completed both 128-token caps, 254 decode tokens in 3.547927262 s. The short thinking answer is incomplete.

## N03 · 04:47:14–04:48:13 UTC · Greedy structured throughput

[05-sat.txt](../scripts/05-sat.txt) records 150 prompt tokens, 8,192 completions, zero reasoning characters, 44.291134754 s and 184.93542885035833 committed decode tokens/s for the full wave. The client parsed 130 complete JSON objects among 131 lines, with a length finish. A capped generation can end within a record. This measurement is a preliminary greedy control. A sampled comparison must include the published presence penalty and use the same time boundary.

## N04 · 04:48:14–04:57:22 UTC · Twelve greedy scenario requests

[06-greedy.txt](../scripts/06-greedy.txt) gives 2,422 prompt tokens, 39,804 completion tokens, 39,792 decode tokens and 534.259717648 seconds, or 74.48062933731639 committed decode tokens/s. The first version of the reducer counted the scenarios from zero in the fixture dictionary and raised `AssertionError` at the first scenario. The sender enumerated the dictionary before filtering, so the fixture indices start at three and send indices start at zero. [07-reduce.py](../scripts/07-reduce.py) now verifies both. Use `python3 07-reduce.py 04-smoke.txt 05-sat.txt 06-greedy.txt` for [07-summary.txt](../scripts/07-summary.txt).

| Category | Requests | Prompt | Output | Decode | Sum response s | Decode/s | Capped |
|---|---:|---:|---:|---:|---:|---:|---:|
| Code | 3 | 421 | 12288 | 12285 | 145.873662 | 84.216711 | 3 |
| Story | 3 | 426 | 12288 | 12285 | 265.894526 | 46.202531 | 3 |
| Translation | 3 | 1189 | 2940 | 2937 | 35.544703 | 82.628345 | 0 |
| Structured | 3 | 386 | 12288 | 12285 | 86.943583 | 141.298524 | 3 |

The 4,096-token JSONL case alone reached 197.963 whole-response tokens/s. The greater than threefold contrast between structured and story means on the same hardware motivates separating the draft acceptance rate from the cost of one verification round. A 12-request aggregate with no reasoning cannot be compared directly to the advertised 75-request makespan.

## N05 · 05:31:02–05:32:08 UTC · Corrected single-user sampling

Use the N02 command with `sampled/target/release q4 df2 16384 1 --client "$b/03-run.py" saturation penalty`. The [release](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/04-release.txt) at `d439739` incorporates the single-slot verifier, presence, candidate selection and attention-boundary corrections in GB10-024–027. The server receives the pinned seed and non-streaming 150-token prompt, temperature 0.6, top-k 20, top-p 0.95, min-p 0, presence coefficient 1 and frequency coefficient 0. This run uses one warmed request followed by the full 8,192-token budget. [Trace](../scripts/08-release.txt) and `python3 07-reduce.py 08-release.txt` yield [the measurement](../scripts/08-summary.txt).

| Measure | lunatic-local | Published ninfer C=1 |
|---|---:|---:|
| Decode tokens | 8,191 | 8,191 |
| Wall time, seconds | 44.84640724 | 32.72 |
| Decode tokens/s, entire wave | 182.645623 | 250.336186 |
| Steady tokens/s over complete intervals | Unmeasured | 251.3 |

The wall-time difference is 12.12640724 seconds. Tying the reported wave would require 37.06% higher throughput or 27.04% shorter elapsed time. The local answer contains 130 parseable objects out of 131 lines and zero emitted reasoning characters. It reaches the length cap. This is a timing workload. It does not establish that all 160 requested records were delivered. [The direct verification run](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-public.txt) matched all 8,192 IDs against the native ordinary sampler at the same settings. Its timer excludes server handling and its development executable differs.

## N06 · 2026-12-14 15:26:09–15:29:29 UTC · Compare release builds in both orders

Use [K05](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/reference/02-experiment-log-and-numerical-results.md) and [the paired summary](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/06-summary.txt). The repeated original N05 build's two observations were 196.793559 and 199.934851 under a lighter measured load. The first release with the parallel draft kernel returned 225.970426 and 226.328690. All four requests produced the N05 answer digest on a fresh service after a warm-up. The median improved 14.0072% and reached 90.3383% of the published whole-wave rate. Keep N05 as a timestamped observation. Use the interleaved pair to attribute improvements.

## N07 · 15:35:39–15:35:52 UTC · Verify the corpus context and reasoning switches

Use the N02 wrapper with `penalty/target/debug q4 df2 131072 1 --client "$b/03-run.py" smoke penalty`. The pre-predictor development server hash begins `01362ef3`. The native target uses the wrapper's native memory probe. GGUF-only `info` returns `No such device (os error 19)` for this directory. [Raw client and server log](../scripts/09-ctx.txt) and `python3 07-reduce.py 09-ctx.txt` give the [reduction](../scripts/09-ctx-summary.txt). The server advertised 131,072 tokens and processed the 150-token JSONL and 198-token AIME prompts with 128 outputs each, 0 and 276 reasoning characters, zero cached tokens, in 2.644809545 s after the warm-up. This is a request plumbing check. AIME expected 277 but there is no answer yet in this deliberately truncated run. The corpus uses the full per-request limits.

The planned run is the N02 service wrapper with `stride30/target/release q4 df2 131072 1 --client "$b/03-run.py" corpus penalty`. Preserve the order in `inputs.json`. A new inspection of upstream `block_fixture_names` verified that speculative decoding puts the three long-decode fixtures before the twelve scenario fixtures before shuffling. The first three actual sends must be SQL, English mystery and CUDA code. The 75 jobs have 15 reasoning requests and 60 ordinary ones. Count all completion tokens except one per request. Use the single measured wall interval around the loop and keep the individual request intervals separately. Keep the other benchmark processes off this GPU during the trial.
