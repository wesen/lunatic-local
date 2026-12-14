---
Title: Experiment log and numerical results
Ticket: GB10-038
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
LastUpdated: 2026-12-14T12:16:16.46487997-05:00
WhatFor: ""
WhenToUse: ""
---

## W01 · 2026-12-14 17:15–17:17 UTC · Establish the time budget

At `e3c590d`, run `python3 ttmp/2026/12/14/GB10-038--reuse-qwen4-hyper-connection-weights-across-verification-rows-on-gb10/scripts/00-attribution.py` from the checkout. This reads the [GB10-028 trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/ring.json.gz) and its existing interval accounting. The L2 reuse patterns are unknown, so use the [separate 339.739 MB read measurement](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/07-results.txt) only to estimate the time equivalent of one copy. Its five observations were 238.66, 233.23, 236.88, 235.77, 235.77 GB/s. The script asserts the kernel launch and register histogram is invariant within each graph group. See [raw output](../scripts/00-cost.txt).

| Width | Graphs on dense path | Graph µs | Down µs | Up µs | Down fraction | If down were free |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 244 | 24,797.992 | 1,249.921 | 1,458.947 | 5.0404% | 1.053080× |
| 8 | 98 | 31,366.971 | 1,527.805 | 1,586.799 | 4.8707% | 1.051201× |
| 16 | 175 | 41,646.466 | 2,358.974 | 1,693.469 | 5.6643% | 1.060044× |

There are 80 launches with 260 output rows and one with 256. One pass over FP8 codes takes (80 × 260 + 256) × 8192 = 172,490,752 bytes. That corresponds to 731.606 µs at 235.77 GB/s. The scalar warp issues 16× this many weight bytes for width 16. Measured time already implies substantial reuse in the memory system. Interval attribution counts each overlapping nanosecond once and measures this trace only. The injector can run earlier when launch dependencies overlap, so an isolated speedup need not have the same graph effect.

## W02 · 17:17–17:19 UTC · Freeze the parity and timing protocol

Stage `reuse38` from `3b3fc97` with the parent ticket's `01-tree.sh`, overlay `crates/cuda/cu/{qwen4_hc_ple.cu,qwen4_common.cuh}` from `e3c590d` and copy [01-run.sh](../scripts/01-run.sh), [01-bench.cu](../scripts/01-bench.cu) and [01-tile.cuh](../scripts/01-tile.cuh) to the same ticket path on the Spark. Run from the parent of the tree in a single GPU session.

```sh
d=ttmp/2026/12/14/GB10-038--reuse-qwen4-hyper-connection-weights-across-verification-rows-on-gb10/scripts
bash reuse38/"$d"/01-run.sh reuse38 >gb38-bench.log 2>&1
# Once the log has been copied to the local checkout as 01-bench.txt
python3 "$d/02-rank.py" "$d/01-bench.txt" >"$d/02-rank.txt"
```

Queued at the end of the serial benchmark chain. The benchmark launches the production kernel and nine geometries with a deterministic input stream seeded like the corpus. The two K partitions and every lane assignment are fixed. T = 1, 2, 4 divides all traced widths, R = 1, 2 divides both output counts. U = 1, 2 tests the instruction-level overlap of consecutive stripes at moderate register cost. The largest tile is included with U = 1 only, since one stripe already needs 40 registers per lane for input vectors alone. The repeated input layout is a cache control. The streaming layout advances to new inputs and weights on all 81 launches.

Each comparison poisons both FP32 output planes, launches on all 81 sets and requires exact finite words against the original. M=4,8,16 yield 168,448, 336,896, 673,792 words respectively. Warm once with the comparison. Repeat nine CUDA-event samples following the established GB10-029 measurement protocol, then repeat all arms in reverse order. Report the mean of the two within-order medians and each paired ratio. Choose the smallest design that gives a consistent streaming improvement in both orders, keep plain decode intact and require actual release checks before keeping a production edit. The simpler alternative is to keep exactly one scalar warp per token and row. The timing experiment measures whether register reuse justifies a separate code path.

`bash -n` passed. A synthetic numeric row with timings 9, 2, 3, 5, 4, 6, 7, 8, 1 yielded a 5 µs median. The same row twice was rejected by the [reducer](../scripts/02-rank.py). No device result was inferred from the host test.

## W03. Measure streaming and repeated inputs

From 19:20:18–19:20:24 UTC the Spark produced the [raw results](../scripts/01-bench.txt). From the scripts directory run `python3 02-rank.py 01-bench.txt >02-rank.txt`. The [ranking](../scripts/02-rank.txt) includes all word comparisons, register usage and both launch orders. The common geometry with four token rows per warp, two output rows and one unrolled stripe had 50 registers and no local memory. For 81 changing inputs it lost at width four, 1,214.368 versus 1,067.728 µs. It won at eight, 1,172.704 versus 1,503.008 µs, and at sixteen, 1,281.072 versus 2,399.904 µs. The within-order speed ratios were respectively (0.83598, 0.92638), (1.28108, 1.28225) and (1.94451, 1.80626).

At width four the same tile on repeated weights was 539.968 versus 834.032 µs. Selecting on the hot result would choose the wrong streaming dispatch. Width eight's best 2×2 two-stripe tile saved another 9.952 µs over 81 launches, less than 0.04% of its measured graph. Select the common 4×2 tile for the two wider cases and leave width four alone. Recheck the implementation on the integrated source before promoting.

## W04. Integrate on v0.4.7 and build a separate kernel control

The baseline is `a0dbbdd6f0061c045f9555ecb294914c672c7e68`. Extract `git archive a0dbbdd Cargo.toml Cargo.lock README.md crates` into a new directory `hc38` under the Spark parent. Set `.probe-root` to the full commit ID, then overlay `crates/cuda/cu/qwen4_hc_ple.cu`, `crates/cuda/src/qwen4_runner.rs` and `crates/cuda/tests/qwen4_kernels.rs` from the implementation commit. The GB10-050 `merge50` directory supplies the original `q4_hc_down_m1_fp8` source. The [generator](../scripts/03-native.py) extracts its body as a distinct control and reuses the signed inputs, 81 weight sets and event measurements of W02. The generated file lives under this ticket's ignored `.external`.

The original and new FMA loops now share the templated `q4_hc_down_rows<T,R>` body. The measured tile has `T=4` and `R=2`. The original path is `T=1,R=1`. Both retain two FP32 partial planes and the same per-lane sequence of 16 adjacent components per stripe. Rust selects the tile only on SM 12.1a for row-wise M in {8,16}, N in {256,260} and K=8192 with the FP8 fast path enabled. A four-row batch measured slower with streaming weights and remains on the one-row mapping. A sentinel fill in the parity test prevents old partials from making a missing write appear correct.

`bash hc38/$D/scripts/03-build.sh hc38`, 20:48:50–20:49:49 UTC. [Compilation and hashes](../scripts/03-compile.txt.gz). The kernel test built in 25.43 s and the release server and runner built in 28.53 s. Submit `bash hc38/$D/scripts/03-test.sh hc38 gb38-compile` serially after the GB10-050 timing runs. Compare ordinary, paired and direct device results before interpreting `bash merge50/$T50/scripts/07-wave.sh merge50 hc38` on a warmed release service. The first remote request to queue the latter job timed out during review. After checking that no session existed, I retried the same experiment using the wrapper already on the Spark. No additional build was necessary.

## W05. Compare all integrated partials to a separate pre-change CUDA symbol

`bash hc38/$D/scripts/03-test.sh hc38 gb38-compile` at 21:27:25–21:27:34 UTC. The [device transcript](../scripts/03-test.txt) passed 15 Rust cases, followed by the targeted verification test under memcheck, racecheck and synccheck with zero errors or warnings. Run `python3 03-summary.py >03-summary.txt` in the ticket scripts directory. [The reducer](../scripts/03-summary.py) uses W03's median-of-nine then mean-of-two-orders estimator. It checked 9,769,984 partial values over the two orders, two input schedules and paired implementations, including the control arm. All matched. The random sign, scale and input generator uses seed 20260811. The 4×2 path used 52 registers, the shared 1×1 version used 27, and the previous path used 40. Local bytes per thread were zero.

| M | Input schedule | Old µs | New µs | Speed ratio |
| ---: | --- | ---: | ---: | ---: |
| 1 | Streaming | 1007.184 | 1051.296 | 0.9580 |
| 4 | Streaming | 1106.672 | 1069.904 | 1.0344 |
| 8 | Streaming | 1499.344 | 1191.840 | 1.2580 |
| 16 | Streaming | 2383.088 | 1295.792 | 1.8391 |
| 1 | Repeated | 484.848 | 488.848 | 0.9918 |
| 4 | Repeated | 825.952 | 818.608 | 1.0090 |
| 8 | Repeated | 1163.552 | 800.704 | 1.4532 |
| 16 | Repeated | 2135.392 | 1163.520 | 1.8353 |

[Both order ratios](../scripts/03-summary.txt) agree on the sign for each comparison. The shared one-row loop fixed the stripe unroll factor to one. The old source let the compiler choose. Test all divisors of its eight stripes with [04-stripes.py](../scripts/04-stripes.py), using the same independent baseline at widths one and four. Run [04-trial.sh](../scripts/04-trial.sh) under `hc38`, repeating both orders in a second process to check for reversal. Neither width changes the 4×2 verification measurements.

## W06. Test end-to-end structured generation

On 2026-12-14 21:40:47–21:43:20 UTC run GB10-050 `07-wave.sh merge50 hc38` from the Spark parent, which calls the GB10-029 ABBA harness. On the uncompressed [transcript](../scripts/03-wave.txt.gz), GB10-029 `06-analyze.py` yields [the reduction](../scripts/03-wave-summary.txt). Both request and answer digests equal the old50 and merge50 digests from GB10-050 U10. The four 8,192-token completions on the 150-token input gave 306.129020, 313.441069, 313.669748 and 303.467726 steps per second. The control mean was 304.798373 and tiled mean 313.555408 (+2.873058%). Both orders improved (+2.388551% and +3.361814%). This is an HTTP result on one structured input. Only the tiled projection changes within this A/B pair. The isolated width-one regression still needs to be addressed.

## W07. Reject the single-row specialization and preserve the original loop

2026-12-14 22:00:00–22:00:06 UTC, Spark parent, `bash hc38/$D/scripts/04-trial.sh`. The [two processes](../scripts/04-stripes.txt) each ran both orders, producing four medians per width and layout. In the ticket scripts directory run `python3 04-rank.py 04-stripes.txt >04-rank.txt`. The [reducer output](../scripts/04-rank.txt) uses the same exact word check as W03. The table reports the mean of the four medians in microseconds for 81 launches.

| Scalar source | Registers | Reused width 1 | Streaming width 1 | Streaming width 4 |
| --- | ---: | ---: | ---: | ---: |
| Original | 40 | 487.392 | 1019.736 | 1110.024 |
| Unroll 1 | 27 | 489.320 | 1082.888 | 1128.840 |
| Unroll 2 | 38 | 489.208 | 1084.432 | 1108.408 |
| Unroll 4 | 40 | 497.688 | 1076.000 | 1153.080 |
| Unroll 8 | 44 | 431.440 | 1047.904 | 1158.488 |

No specialization beat the width-one original in streaming time. Even the best option here, full unrolling, lost in three of the four streaming comparisons despite a favorable repeated-weight result. The original kernel has two independent four-pair loops for a row. Keep that entire function unaltered for the generic path. Retain a dedicated kernel for the four-token, two-output calculation. This duplicates the arithmetic order because the common loop changed actual decode cost. It removes the now unused template parameters. Removing just the added `3d` section recovers the exact file from `a0dbbdd`. Its new SHA-256 is `0dcc89229766ef9f17a7218d618e77c010e67c8215583bbe522ca1df8f618272`.

Prepare `hc38b` from `0e1fd35` with this single CUDA file overlaid. Rerun `03-build.sh hc38b`, `03-test.sh hc38b gb38-compileb` and [05-wave.sh](../scripts/05-wave.sh). The updated `03-summary.py` takes an optional filename. Its output on the W05 fixture remains byte-for-byte identical. Keep this isolated pair separate from the subsequent indexer and dependency changes.

## W08 · 2026-12-14 23:40:27–23:44:20 UTC · Verify the retained scalar and tiled paths

Executed the W07 commands on the Spark in sessions `gb38-compileb`, `gb38-checkb`, `gb38-waveb`. All exited zero. Read the [compile record](../scripts/05-compile.txt.gz) and [device transcript](../scripts/05-test.txt). Run `python3 03-summary.py 05-test.txt >05-summary.txt` from the ticket scripts directory. All 15 Rust tests passed in 3.28 s and the focused test passed again under memcheck, racecheck and synccheck. Zero errors and zero hazards. The [integrated comparison](../scripts/05-summary.txt) matched every one of 9,769,984 partial values. The scalar loop used its original 40 registers. The 4×2 kernel used 52. Neither used local memory.

| M | Streaming old µs | Streaming final µs | Old / final | Repeated old µs | Repeated final µs | Old / final |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 1,022.192 | 1,019.232 | 1.00290 | 488.512 | 488.672 | 0.99967 |
| 4 | 1,090.352 | 1,101.712 | 0.98969 | 818.928 | 819.920 | 0.99879 |
| 8 | 1,513.712 | 1,191.552 | 1.27037 | 1,188.208 | 814.864 | 1.45817 |
| 16 | 2,383.072 | 1,293.632 | 1.84216 | 2,144.896 | 1,067.664 | 2.00896 |

The M=4 streaming ratios were 0.93552 and 1.04713 despite the unchanged scalar mapping. Treat that mixed sign as timing variation. Both orders improved at eight and sixteen rows. At M=1 the new stream ratio is consistent with keeping the original implementation, in contrast to the earlier shared loop.

Run [05-wave.sh](../scripts/05-wave.sh) from the GB10 working parent with the staged trees in W07. Apply [the GB10-029 reducer](../../GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/06-analyze.py) to the uncompressed [05-wave.txt.gz](../scripts/05-wave.txt.gz). The [reduced output](../scripts/05-wave-summary.txt) gives rates 279.682153, 309.068653, 313.060221, 308.466557 for A1, B1, B2, A2. A is `merge50` and B is `hc38b`. The GB10-029 estimator reports 294.074355 and 311.064437 intervals/s, +5.777478%. Both pairs improve (+10.507106%, +1.489194%). All requests and all replies have the same respective hashes across the four trials. The first control was slower than the last. The processed CPU busy percentages were 19.319, 48.010, 46.296 and 43.430. This series measures the complete system under the observed conditions. It cannot isolate a stable 5.78% production effect. The decision rests on the combination of both paired signs, the independent partial test, W06 and the absence of a new scalar kernel. Retain the tile only for rowwise M=8 and M=16 on SM 12.1a with the validated geometry.
