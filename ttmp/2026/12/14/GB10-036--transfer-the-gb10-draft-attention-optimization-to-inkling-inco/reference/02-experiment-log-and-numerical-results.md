---
Title: Experiment log and numerical results
Ticket: GB10-036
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
LastUpdated: 2026-12-14T11:57:57.631038341-05:00
WhatFor: ""
WhenToUse: ""
---

## A01. Reconstruct attention visibility and the cost ceiling

From the repository root run `python3 "$D/scripts/00-masks.py"`. At 17:00 UTC on 2026-12-14 it read the original 113 graph spans from GB10-007 and reused `02-nodes.py` to charge kernel overlap once. The five serial `q4_df2_attn_ring` invocations per verification round averaged 270.5282832 microseconds in aggregate, median 264.416. Their share of the original **short** graph span was 0.00653527331. Even eliminating that cost entirely would give only 1.00657826× for an unchanged round count and overlap. No result for long context follows from this calculation. See `00-masks.txt`.

The serial reference reads committed keys in \([\max(0,c+t-2047),c)\), followed by proposal rows \([0,t+1)\) for causal Qwen4 or \([0,8)\) for noncausal Inco. Here \(c\) is committed length and \(t\) the query's position in the block. At a full ring, Inco row zero sees 2,055 total keys and row seven sees 2,048. Clamping the sum to 2,048 drops valid context. The independent enumeration compared every address with the 16-way partition for both shapes, all eight positions and 23 lengths. These include the first key, the original microbenchmark sizes, every position within one block of wrap, a repeated wrap and the long GB10-012 length. All 368 rows agreed. All 24 query pairs share a KV head in their respective mapping. Each physical ring through the final supported slot fits signed 32-bit addressing for the specialized shapes.

## A02. Generate independent controls and schedule GPU checks

Commit `cd98d0bd7857264490d690c359b67b59e9317c22` factors the existing Qwen4 reduction into a CUDA template. Its 16:2 causal wrapper preserves the previous symbol. Its 32:8 noncausal wrapper has the same 256-thread geometry. Both assume head width 128 and window 2,048 on SM 12.1a. The generic route is unchanged. The integration test covers an empty and full ring with reversed physical slots. It makes the oldest visible keys much heavier than other ring positions. One BF16 unit on this positive-valued fixture allows final rounding of nearby FP32 reductions. `rustfmt +1.90.0 --edition 2021 --emit stdout` parsed both changed Rust files. The CUDA template follows the existing `LF_DEV` and `LF_KERNEL` pattern from `qwen4_ops.cu`.

`python3 "$D/scripts/01-generate.py"` reads the two pinned GB10-029 CUDA probes and extracts the original Qwen4 body from `git show f93ca08:crates/cuda/cu/qwen4_dflash2.cu`. Its generated `.generated/01-bench.cu` has SHA-256 `7a8a8e9a2e8d75cec041b27dd07b7d4eb03f853961142b588dd8bbdbb087a778`. See `01-generate.txt`. The prior benchmark protocol uses seed 20260811, nine measurements of 32 launches for each shape and position, and host FP64 comparison for all elements. The Qwen4 wrapper must also agree with the original paired kernel exactly. Inco alternatives cover one, two and four heads per block. Four is the largest same-KV group. Use the GB10-029 range of reduction widths, excluding shapes exceeding the original shared-memory limit.

Set up the isolated GB10-002 tree `inco36` at `cd98d0b`. Include these scripts, the generated probe, GB10-029 `04-test.sh` and GB10-012 `00-record.py`. From the parent run `bash inco36/$D/scripts/01-hardware.sh inco36 >gb36-hardware.log 2>&1` and save its exit code in `gb36-hardware.rc`. The job was queued as `gb36-hardware`. The Rust test harness runs the full Qwen4 integration binary, then memcheck, racecheck and synccheck on the two ring cases.

## A03. Register the whole-request experiment

After the hardware checks, run `bash inco36/$D/scripts/02-pipeline.sh inco36` from the same parent. This was queued as `gb36-paired` at 17:04 UTC. Verify six exact Qwen4 comparisons before the two release builds. The initial build deletes only the new dispatch arm. The second restores it. GB10-012 instrumentation saves answer and follow-up IDs after the timed section. Temporary changes to both files are restored. The production app does not use the instrumentation.

Each version first runs the existing five-case parity harness. The ordinary controls use 8,192 and 31,744 input tokens, exactly GB10-012's sizes. Four independent launches in serial, pair, pair, serial order repeat tg128, both long-context follow-ups, GB10-004's three short HTTP prompts and GB10-006's 40 requests. Reverse order balances linear clock drift. The already provisioned Spark inputs matched hashes `47a1ada8082a615aa24a4f05323378e51595da09270d18635595994c1073e7aa` and `28d851adc27b96b20fccb2d8b94cd7fde7a2852ef9aab10483509cbd0c64c8b9` respectively. The draft configuration SHA was `d094e435eb939e01fca6297f637c5af35e3da4b552f8e1ab0a181cd278a1cefa`. The hardware and release results are pending at registration.

## A04 · 2026-12-14 17:22–17:24 UTC · Validate joint direct and HTTP analysis

From the repository root run `python3 ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/scripts/04-probe.py`. This [synthetic control](../scripts/04-probe.py) reuses actual raw rows from GB10-008 and GB10-012 for all four trial slots. The first parser expected an extra newline after ENDHTTP when the next block immediately began. The split had consumed that newline. Supplying the section terminator explicitly fixed the check. The [probe output](../scripts/04-probe.txt) then reported 0% change on seven measures, including 108.6 for the 40-request category statistic. A corrupted final follow-up position was rejected.

For the real trace, use [04-reduce.py](../scripts/04-reduce.py) from the repository root with the filename of the paired log, optionally gzip compressed. It reuses GB10-004 `21-verify.py` for the three short prompts and GB10-006 `03-summary.py` for 40 categorized requests. Temporary split logs stay in this ticket. Short HTTP reports the within-run median of first-to-last SSE content rate across nine rows. The type statistic is the mean of eight medians, each formed from five one-decimal per-request rates. Also report pooled decode intervals over pooled post-first-token wall time and pooled completion tokens over pooled whole-request time. For each statistic, compare the mean of the two trial values per arm and show both individual ratios. For long retrieval require the same stop-inclusive answer, all 128 continuation IDs and final live position against ordinary decode. The intermediate answer position can be ahead because Inkling rolls back the unused part of a speculative round before the next user turn.

## A05. Hardware results at both head geometries

The [complete device log](../scripts/01-bench.txt) ran at 18:28:48–18:29:25 UTC with NVCC 13.0.88, GB10 driver 580.178.04, no active compute at entry and 2,411 MHz reported SM clock. The six Qwen4 checks each matched all 16,384 BF16 elements of the original paired kernel. The new version used 90 registers instead of 83 and took 49.189 instead of 48.168 μs at 2,048. The generic comparison there was 678.571 μs. The Qwen measurement is a single microbenchmark. The test suite passed 15/15, then memcheck, racecheck and synccheck each passed both selected ring tests, with zero reported errors or hazards.

| Inco context | Serial μs | Paired μs | 16 groups × 4 heads μs | Paired BF16 values different from serial | Maximum absolute error against FP64 for both |
|---:|---:|---:|---:|---:|---:|
| 0 | 5.290 | 5.927 | 4.134 | 12 | 0.00569426673 |
| 150 | 55.275 | 10.283 | 10.220 | 10 | 0.00194694567 |
| 1,024 | 343.885 | 42.985 | 38.983 | 18 | 0.000649747353 |
| 2,047 | 678.383 | 82.375 | 76.192 | 20 | 0.000472941571 |
| 2,048 | 678.549 | 82.090 | 76.005 | 15 | 0.00048253217 |
| 8,342 | 678.661 | 82.187 | 75.857 | 26 | 0.000488160108 |

The implementation candidate used 83 registers and 16,768 shared bytes. The four-head alternative used 128 registers and 33,536 shared bytes. At 2,048 the latter would save a further 6.085 μs per invocation, compared with the first 596.459 μs saved by the paired implementation. Given the narrow additional saving, keep the paired geometry as the whole-service candidate with the existing Qwen merge. The larger variant remains available as an experimental control. The parallel reduction reordered a small number of final BF16 roundings. On this particular 2,048 case, serial RMSE was 0.0000628259084 and pair RMSE 0.0000628259065. Different internal draft values require a separate check of all committed target IDs.

## A06. Measure end-to-end release runs

The [full transcript](../scripts/03-paired.txt.gz) covers 18:29:25–19:16:53 UTC. Its decompressed SHA-256 is `2503b22933b0ac6bee546458574c52b7b521d8c2f4fa76ab572336905809931d`. Both builds completed. The first direct run after the link started at 19:02 UTC. The brief accuracy pilots of GB10-045 ran during CPU linking only. A separate CPU-only GB10-047 compile overlapped roughly the last 37 seconds of arm four’s 40-request sequence. Interpret timings accordingly. The earlier order pair also improves on all four longer or pooled statistics. Run `python3 "$D/scripts/04-reduce.py" "$D/scripts/03-paired.txt.gz" >"$D/scripts/04-summary.txt"` from the checkout root. The [summary](../scripts/04-summary.txt) validates each alignment and provides the per-request category observations.

| Measure in tokens/s | Serial 1 | Paired 2 | Paired 3 | Serial 4 | Change in mean |
|---|---:|---:|---:|---:|---:|
| Direct tg128 | 135.38 | 125.36 | 128.49 | 129.86 | −4.2942% |
| 8,192 follow-up | 110.58 | 113.54 | 115.72 | 106.65 | +5.5379% |
| 31,744 follow-up | 97.31 | 98.54 | 101.34 | 93.47 | +4.7699% |
| Short SSE median | 78.37418 | 74.77987 | 75.67468 | 74.32131 | −1.4676% |
| Mean of 8 category medians | 105.8125 | 110.525 | 111.5625 | 104.35 | +5.6742% |
| Type panel, pooled whole request | 85.35551 | 87.80420 | 89.00646 | 85.83732 | +3.2816% |
| Type panel, pooled decode | 91.58136 | 94.26971 | 95.58008 | 92.00902 | +3.4094% |

Both parity runs matched 5/5 prompts. All 36 short responses met the exact check. The 160 type-panel responses (40 × 4) agreed on digest, usage, finish reason and identity, with 7,773 visible tokens and 40 natural stops per trial. Every long retrieval produced the same three output IDs as the corresponding ordinary control, followed by 128 identical continuation IDs and the same final position. Intermediate positions were two tokens ahead in the speculative runner. Ordinary long follow-ups delivered 46.40 and 42.83 tokens/s. Short SSE order effects had opposite signs. The four direct binary-search tests each accepted 108 proposals across 19 rounds, but the two pairs had differing numbers of verified columns. A direct throughput decrease on both orders warrants an independent repeat.

## A07. Register fresh short repeats

The [first calculation](../scripts/05-control.txt), via `python3 05-stats.py 03-paired.txt.gz`, gives sample standard deviation 4.4876 percentage points across the two ordered ratios and a geometric effect of −4.2808%. Dividing by the square root of eight pairs gives a rough standard error of 1.59 percentage points, less than half that initial effect. This is a workload-sizing heuristic based on only two pairs. Eight pairs also permit two full repetitions with each starting order. Each process pays its own startup and performs the existing 24-token warm pass before timing the next 128 outputs. No additional CPU compilation is scheduled during these timed repetitions.

Run `bash inco36/$D/scripts/05-repeat.sh >gb36-repeat.log 2>&1` after GB10-047 and before the NInfer launch. Keep the exact builds from A06. The [launcher](../scripts/05-repeat.sh) uses four blocks ABBA, BAAB, BAAB and ABBA and [analysis](../scripts/05-stats.py) groups adjacent opposite-arm observations. Report fresh and combined results independently. This check resolves the reliability of the short result. The long and full-panel results are kept as measured.

## A08. Check short-run dispersion and build on the repaired source

The [two builds](../scripts/06-refresh.txt) used the same `02-release.sh` commands as A06 in the new `ink48rel` directory with the learned-scale repair `cd83701`. The serial build took 16m52.339s and the paired build 15m44.112s, from 19:37:35 to 20:10:12 UTC. This compilation used the host during quality experiments, so the [repeat script](../scripts/05-repeat.sh) waited until both builds and GB10-049's untimed measurements completed. It then ran the original binaries in `inco36` for the registered additional sixteen launches from 20:10:13 to 20:14:13. The small GB10-039 preprocessor probe also ran on CPU at 20:11:23. No other benchmark used the GPU.

Use `python3 05-stats.py 03-paired.txt.gz 05-repeat.txt >05-stats.txt`. The [new runs](../scripts/05-repeat.txt) and original block together give [ten paired ratios](../scripts/05-stats.txt). Geometric change was −0.158789%, sample spread 3.012758 percentage points, min 0.925986 and max 1.031395. Means 131.305 and 131.104 tok/s, medians 131.08 and 131.89. The first four-launch block gave −4.280769%, the new ones +1.223116%, +2.278295%, −0.165280% and +0.277897%. The original short decline did not repeat consistently. The corrected release suite uses `bash ink48rel/$D/scripts/03-compare.sh ink48rel` after the last block.

## A09. Re-establish the ordinary reference after fixing the target

At 20:14:13–20:29:29 UTC on 2026-12-14, `bash ink48rel/$D/scripts/03-compare.sh ink48rel` ran both corrected releases. The original HTTP controls were invalid after the target calculation changed. The first reduction attempted from the scripts directory missed the project-relative GB10-004 import. From the project root the original-control check rejected the first short code digest. I retained [the full transcript](../scripts/06-renew.txt.gz), ran `bash ink48rel/$D/scripts/06-control.sh` to establish ordinary controls with the same target from 20:51:19 to 20:55:24 and saved [the ordinary responses](../scripts/06-control.txt.gz). Only this second measurement of the ordinary controls overlapped CPU builds and the short host-side score reduction. The ABBA times come solely from the earlier isolated GPU run.

The [updated reducer](../scripts/04-reduce.py) accepts the corrected ordinary file as an explicit second input. It compares every original control with the replacement and reuses all existing per-row checks. Running it with the original ABBA file alone reproduced `04-summary.txt` byte-for-byte. From the project root use `python3 "$D/scripts/04-reduce.py" "$D/scripts/06-renew.txt.gz" "$D/scripts/06-control.txt.gz" >"$D/scripts/06-renew-summary.txt"`. [All observations](../scripts/06-renew-summary.txt) include each rate and the two ordered contrasts.

| Metric in tokens/s | Serial A1 | Pair B1 | Pair B2 | Serial A2 | Change |
|---|---:|---:|---:|---:|---:|
| Direct tg128 | 143.27 | 140.80 | 146.27 | 145.94 | −0.7399% |
| Direct follow-up 8,192 | 108.06 | 115.01 | 119.79 | 109.25 | +8.0484% |
| Direct follow-up 31,744 | 91.27 | 98.21 | 97.07 | 93.67 | +5.5910% |
| Short HTTP median | 82.50921 | 83.18841 | 83.51945 | 83.11938 | +0.6516% |
| Mean of eight category medians | 112.35 | 116.0875 | 116.7875 | 113.825 | +2.9623% |
| Category panel, pooled wall time | 90.59937 | 95.09981 | 95.33106 | 92.52242 | +3.9914% |
| Category panel, pooled decode time | 96.96562 | 102.01663 | 102.24980 | 99.06065 | +4.2036% |

All nine short digests changed across target versions. Thirteen of 40 category digests stayed the same. Within the repaired target, **196 of 196** speculative HTTP responses equaled their corresponding ordinary controls under the registered checks. There were 7,991 completion tokens per 40-request panel with no cached tokens and natural stops throughout. Five direct parity prompts matched in both variants. All four runs at both long contexts matched ordinary answer IDs, subsequent position and 128 follow-up IDs. The direct long improvements had the same sign in both orders. Retain the paired Inco specialization. The short direct change lies inside the observed dispersion from A08. Do not combine rate observations across the target arithmetic change or compare these reasoning-disabled HTTP rates to the GB10-009 checkpoint-template figures as matched samples.
