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

## N08 · 15:47:31–15:50:18 UTC · Recheck the full structured request with the periodic predictor

The comparison uses [four release service traces](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/06-abba.txt) and [the paired reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/06-summary.txt). Follow [GB10-030 C06–08](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/reference/02-experiment-log-and-numerical-results.md) for command lines and the response audit. The original parallel draft build returned 225.654700 and 226.227115 intervals/s. The two predictor trials have median 323.903959 intervals/s, a 43.3578% paired-series improvement over 225.940908 and 29.3876% above the published 8,191/32.72 full wave. The public table's other rate of 251.3 covers steady intervals. The output hash is `b5c9e22257e02fd5907b07fff4047ebafa82abdcad2678d9999dd98061f2245e` throughout. The method measures generation on a constrained repeated pattern. The actual answer has 130 complete objects and a partial record, with one discontinuity in the expected sequence and different status counts from the requested periodic distribution. The original and optimized responses share these deficiencies. No general workload advantage follows from this result.

## N09 · 15:50:18 UTC onward · Single-request concurrency across all 75 sends

Queued immediately behind N08 as `gb22-corpus` in tmux on the Spark. Stand in the parent of the code trees. Put the files in `repo` in the same relative locations, and use `bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh stride30/target/release q4 df2 131072 1 --client repo/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/03-run.py corpus penalty >gb22-corpus.log 2>&1`. Save the exit status as `gb22-corpus.rc`. Use this workload alone, with no further builds on the Spark until the server exits. The launch uses the same binary as both optimized N08 requests, SHA-256 `d529510e4a101d07b06d633d7a8a8b72235d975d3c93f00d7adc3a713fc94ba8`.

An intermediate observation at 16:10:27 UTC found 14 completed requests, 109,376 completion tokens and 1,067.858479999 s since measurement began, or (109,376 − 14)/1,067.858479999 = 102.412 intervals/s. The first AIME item, number 15, was capped at 65,536 outputs at 109.4911 output tokens/s including the first. The next CSV and dialogue runs returned 137.5567 and 58.2361 on that same per-response clock. These are progress checks, excluded from any final score until a complete log is available. The 15th send is AIME number 30. Inspect with `grep '^DONE ' gb22-corpus.log | tail -3`. The send ordinal is zero based.

## N10 · 16:11–16:12 UTC · Distinguish output mix from execution speed

The [phase rows](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L223-L229) came from the publication commit. Table SHA-256 at `dc60e8e9` is `3e5c07360b52dc273bdc2dab51633c048d4bad3883168d648090e73b11a80a95` for the entire Markdown file. The measurement revision differs from the publication. The workloads match as checked in N01. The reference column reports each engine's decode rate averaged over individual requests. The local nonstreaming client has no separate engine clock. Compare makespans directly and use the groups for diagnosis. Each group is one AIME problem or a category of three non-thinking scenarios. The completion mean, sample standard deviation, natural stops, client rate and fraction of measured response time all matter.

Extended [07-reduce.py](../scripts/07-reduce.py) for the complete corpus. The optional estimate applies our observed pooled client rate within each group to the other run's approximate token counts, from its rounded mean completion lengths. It weights by sums of intervals, with time equal to the sum of (group intervals divided by local group throughput). It cannot control for length effects within a group, model differences or token content. The actual local elapsed time remains primary.

The Python probe `from statistics import mean,stdev` on [1,2,3] gave 2 and 1.0. Run `python3 07-reduce.py 04-smoke.txt 05-sat.txt 06-greedy.txt | diff -u 07-summary.txt -`, and the equivalent one-input comparisons for 08 and 09. All three prior outputs remained byte identical. Calling `detail` on the twelve non-warm-up replies from 06 with `full=False` reproduced the 141.29852 pooled structured rate and 46.20253 story rate. For the corpus use `python3 07-reduce.py 10-corpus.txt >10-summary.txt`.

## N11 · 17:03–17:41 UTC · Preserve the interim observations and define the optimization budget

The observed order was stable throughout. For a progress check, read only the completed rows with `grep '^DONE ' gb22-corpus.log | awk '{o+=$7; t=$NF} END {print NR,o,t,(o-NR)/t}'` on the Spark. No other benchmark issued GPU work during this service run. Between 17:31 and 17:34 UTC I probed packages, prepared a source checkout and ran CMake compiler identification in GB10-040. Those small CPU and network operations overlapped the fourth #30 response. The large archive transfer and full build remain queued. Each recorded observation below is a prefix of the same run.

| Observed UTC | Completed | Completion tokens | Elapsed s | Intervals/s |
|---|---:|---:|---:|---:|
| 17:03 | 55 | 460,581 | 4,147.416454946 | 111.04 |
| 17:15:46 | 59 | 538,405 | 4,872.518226265 | 110.486 |
| 17:23:33 | 60 | 603,941 | 5,466.268690596 | 110.474 |
| 17:29:10 | 66 | 649,319 | 5,888.690151946 | 110.254 |
| 17:33:19 | 68 | 654,348 | 5,974.211823522 | 109.517 |
| 17:37:37 | 70 | 705,162 | 6,415.000426725 | 109.913 |

By trial 59 all five AIME 15 draws reached the cap without an answer in the visible channel. Keep each in the time calculation. Compare only final visible numeric boxes to the fixed oracle, using the last numeric box when present. The reasoning character count is a separate measurement. These few problems do not estimate overall math accuracy.

[11-budget.py](../scripts/11-budget.py) uses \(D=\sum_i(c_i-1)\) and computes the time saving \(S=T-D/(723902/5046.15)\) needed to equal the published rate at unchanged local output length. A group of duration \(G>S\) would have to improve by \(G/(G-S)\) if it alone made up the shortfall. A smaller group cannot close the gap in isolation. This is a sensitivity calculation. A four-group host probe at 1,000 intervals over 10 s returned 3.02923600156 s to save and a factor of 2.53709 for a 5 s group. The structured reference lookup recovered the exact 323.9039589374 median from GB10-030.

## N12 · 17:48:35–17:51:32 UTC · Reduce the complete public schedule

The server stopped at 17:48:36, status 0. Preserve the original [stdout and stderr](../scripts/10-corpus.txt), SHA-256 `c16612ea2a230b767e1fe47ab9c5af9831c43182f0bdf0f77a50fb75831f669c` (1,028,863 bytes, 257 lines, same on both hosts). The first 15 lines include an unsuccessful GGUF info check against a native model. The wrapper used the native check, confirmed model q4 and length 131072 and completed its warmup. For the same pinned `inputs.json` from N01 and binary from N09, run these in the ticket's `scripts` directory.

```sh
sha256sum 10-corpus.txt
python3 07-reduce.py 10-corpus.txt >10-summary.txt
python3 11-budget.py >11-budget.txt
MPLCONFIGDIR=/tmp/gb10-mpl python3 11-plot.py
```

The [reduction](../scripts/10-summary.txt) found exactly 75 measured responses, 15,715 prompt tokens (published difference zero), 776,377 completion tokens and 776,302 decode intervals. The client timer read **7,086.893719277 s**, giving **109.54051672715 intervals/s**. The sum of response times excludes 0.023868459 s between requests. This explains the slightly higher 109.540886 in the output line beginning `all`. No response was removed for reaching its cap. There were 27 natural stops, compared to 31 published.

| Group | N | Stops | Mean output | Sample SD output | Seconds | Pooled intervals/s |
|---|---:|---:|---:|---:|---:|---:|
| AIME 01 | 5 | 5 | 1,007 | 61.36774 | 26.64407 | 188.78499 |
| AIME 15 | 5 | 0 | 65,536 | 0 | 3,034.72020 | 107.97536 |
| AIME 30 | 5 | 4 | 49,156.6 | 12,896.63504 | 2,046.71363 | 120.08422 |
| Code | 15 | 0 | 4,096 | 0 | 473.89692 | 129.61680 |
| Story | 15 | 3 | 3,971.46667 | 346.854 | 979.22453 | 60.82058 |
| Translation | 15 | 15 | 1,028.46667 | 133.14646 | 158.86081 | 97.01574 |
| Structured | 15 | 0 | 4,096 | 0 | 366.80969 | 167.45741 |

The nine math stops contained the expected final numeric box (277 for #1 five times, 393 for #30 four times). The other six reached the cap with no numeric box, including every #15. Report 9/15 on that narrow test. The five 4,096-token JSONL responses contain 66, 66, 65, 66 and 66 parseable whole objects. Repetition improves throughput regardless of the semantic quality of the fields. Independent safety checks for changing sparse-attention layouts are in GB10-032.

The public full-wave rate is 723,902 / 5,046.15 = 143.45629836608. Substituting their approximate per-group lengths gives 723,901.5 intervals / 6,640.948401454 s = 109.00574078267. Different completion lengths alone cannot explain the discrepancy in this group-level estimate. The [time budget](../scripts/11-budget.txt) shows 1,675.475685759 s to recover at the same local lengths, equivalent to +30.96186% throughput or −23.64189% duration. #15 and #30 account for 573,453 intervals and 5,081.433822 s. Changing only their execution would require 112.8526 → 168.3676 intervals/s. All 15 structured runs took less than a quarter of the required saving. See the [chart](../scripts/gb10-022-workloads.png). The estimator fixes rates within a group, so it cannot explain how token difficulty and context position change inside a response. GB10-040 compares the two stacks on one machine.
