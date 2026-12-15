---
Title: Experiment log and numerical results
Ticket: GB10-039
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
LastUpdated: 2026-12-14T12:25:08.698632443-05:00
WhatFor: ""
WhenToUse: ""
---

## L01 · 2026-12-14 17:24–17:26 UTC · Separate visible length from context capacity

At `c9a7424` run `python3 ttmp/2026/12/14/GB10-039--accelerate-exact-long-context-qwen4-pool-selection-on-gb10/scripts/00-scale.py` from the repository root. [The output](../scripts/00-scale.txt) separates the 48 sparse graphs in [GB10-028's original trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/ring.json.gz) from the dense prefix. The overlap accounting is identical to the earlier report. For context capacity 16,384, the ten scoring launches per graph took 141.896 µs at width eight and 267.709 µs at width sixteen. Selection took 170.568 and 183.466 µs respectively. The sample contains eight and forty graphs. These are short sparse observations just after the transition. They cannot establish latency at 64K.

For single-slot generation with a device position pointer, `Qwen4Runner::forward_body` sets `max_pools_vis` to the reserved pool capacity. The grid uses eight warps for eight pools of four tokens each. On every row past 512 visible pools the existing scorer stages 512 query values, synchronizes and then tests the pool index. Work issued for unneeded pools grows with the configured cap. At 131,072 tokens and eight rows the grid contains 32,768 blocks per layer. Only 2,048 contain a visible pool at 8,192 tokens, 8,192 at 32,768, and 16,384 at 65,536. The model counts issued loads. L1 and L2 hits prevent a direct conversion to DRAM traffic.

## L02 · 17:26–17:29 UTC · Register two changes and isolated timing

The supported experiment is single-slot native Qwen4 with the model's four query heads of width 128, pooled E4M3 keys with FP16 scales, 4-token pools, 512 retained pools, a 2,052-entry output stride and finite nonnegative FP32 scores. Compare at 1, 4, 8 and 16 rows, with the final length at the original budget, first sparse row, a partial pool at 2,063, and powers of two from 8,192 to the actual 131,072 allocation. Timed sizes begin at the previous 8K long-generation check. Check the entire score buffer bitwise against `q4_qsa_indexer_score`. Compare selected indices, counts and untouched padding with stable descending host sort and ascending positional reorder. Include flat values, four repeated values spanning warp boundaries and nearby FP32 keys.

- [01-score.cuh](../scripts/01-score.cuh) uses the grid-stride pattern of `q4_qsa_idx_score` from `qwen4_ops.cu`, retaining the actual per-head scaling and numbered warp lanes. The older FP16 kernels use different data layouts and round scores before ordering. Test one, two and four query rows per warp. Keep a full 16-scalar query per row in registers. Try one, two, four or six 256-thread blocks per SM across the grid. The GB10-001 probe found 48 SMs and at most 1,536 resident threads per SM. Doubling query registers narrows the higher-occupancy choices. The simpler alternative is a one-row loop and a fixed cap on block count.
- [01-radix.cuh](../scripts/01-radix.cuh) retains the four-byte key. The block computes descending bin counts in parallel. Stop descending when the selected bin is needed in full. Otherwise preserve the number of ties needed within its prefix. Each warp then handles 1, 2, 4 or 8 consecutive 32-pool segments, from the existing one ballot per warp up to a tile of 2,048 pools at eight warps. Compare atomics to same-bin aggregation using `__match_any_sync` already present in `inkling2_moe_sm120.cu`. The simpler alternative retains the existing scalar 256-bin walk. For each candidate pool the exact destination rank is the number of strictly greater predecessors plus the smaller of equal predecessors and the tie quota.
- [01-bench.cu](../scripts/01-bench.cu) takes nine samples per shape as in GB10-029. Each observation includes ten consecutive launches to match the number of indexed layers. The reported microseconds are per layer. Each case is warmed by its full parity comparison. Actual layers have different keys. This isolated repeat therefore favors reuse and needs an independent full-generation trial.
- [02-check.py](../scripts/02-check.py) compares the rank and early exit rules with a stable sort. The [CPU run](../scripts/02-check.txt) passed all 123,792 combinations of ordered tuples of lengths two through seven and nontrivial budgets over four keys varying at different bytes. Length seven is the maximum DFlash proposal count. It also passed 72 combinations of 12 transition and segment boundaries with six tie densities. This tests the ordering algebra only. The standard library probe `geometric_mean([1,4])` returned 2.0.

Stage `scorer39` from `3b3fc97` using GB10-002's `01-tree.sh`, overlay `crates/cuda/cu/qwen4_qsa.cu` and `qwen4_common.cuh` at `c9a7424` and copy `01-*` to the same ticket path. Run from the parent of the tree. The Spark session `gb39-bench` was queued at 17:28 UTC behind `gb38-bench`. `bash -n` passed.

```sh
d=ttmp/2026/12/14/GB10-039--accelerate-exact-long-context-qwen4-pool-selection-on-gb10/scripts
bash scorer39/"$d"/01-run.sh scorer39 >gb39-bench.log 2>&1
# After returning the completed log to the matching scripts directory
python3 "$d/03-summary.py" "$d/01-bench.txt" >"$d/03-summary.txt"
```

[01-run.sh](../scripts/01-run.sh) repeats the near-transition and 8K eight-row checks under memory, race and synchronization checking. [03-summary.py](../scripts/03-summary.py) reports each shape and the geometric mean, worst and best ratios. Keep production changes only for a coherent winning shape range and rerun on the real model.

## L03. Select the grid and selection geometry

On the Spark, 19:20:25–19:20:36 UTC, [the full launch sweep](../scripts/01-bench.txt) passed all 68 host-ordered cases and three sanitizer modes. The [reduction](../scripts/03-summary.txt) shows one query per warp and a total budget of six blocks per SM gave geometric speedups of 2.1853× for a single row and 3.3325× for four, eight and sixteen rows. Minimum improvements across those groups were 1.3462× and 1.4977×. This is a bound on queued work. The 1,536-thread SM can hold at most six 256-thread blocks even before register constraints. Eight consecutive ballots per warp without match aggregation gave 3.5277× and 3.1027× geometric speedups, minima 2.9488× and 2.6629×. For eight rows with 131,072 reserved positions, the score and top-k times at 8,192 visible positions fell from 83.776 and 20.7904 to 10.4256 and 6.1728 µs. At 131,072 they fell from 188.176 and 98.4128 to 116.8544 and 36.9568 µs.

A [one-kernel compile](../scripts/04-arch.sh) at 20:11:23 confirmed [sm_121a and __CUDA_ARCH__ 1210](../scripts/04-arch.txt). Keep old launch behavior for unmeasured hardware. Verify the selected geometry inside the native runner after integrating upstream in GB10-050.

## L04. Integrate the selected pair of kernels

Stage `score39` from `0e1fd35ade61d0446b2851d993cd7cedf1ee51b6` and apply the three SHA-256-pinned files in [05-build.sh](../scripts/05-build.sh). This tree contains the 4×2 projection measured in GB10-038. Keep `merge50` as a source for the original indexer. [05-native.py](../scripts/05-native.py) retains an independent copy of both original symbols and splices the integrated implementations into the 68-case harness. Compare the untouched score function, the refactored generic function and the register-resident decode version. Compare the original and the new emission kernels. Use the same `lf_f32_mono_key` as before. The fixed FP32 histogram prefix is a lower bound for the selected bin if the scan reaches the exact target. Otherwise the final equal-score quota resolves the boundary by ascending pool ID.

The runner gate uses the SM121a, nonbatched, unsharded path with 1–16 rows, four query heads, dimension 128, compression ratio four and budget 2,048. These are the observed dimensions, including partial verification widths. The row stride is 2,048 + 4 = 2,052 integers. Every row starts on an `int4` boundary. At most three tail IDs follow the 512 selected complete pools. Earlier dense and other model paths retain the existing implementation. The row grid cap is `ceil(48 × 6 / rows)` blocks along x. The kernel uses a grid-stride loop so every live pool is visited even when the graph was recorded for a much larger context.

On 2026-12-14 the [build](../scripts/05-build.txt.gz) completed at 21:45:14 UTC. The release server SHA-256 was `fb55548413c3a169747c0c7f4d5c7b910a3006efa7efac429d41bd6a9c10b978`. Run [05-test.sh](../scripts/05-test.sh) with arguments `score39 gb39-build` from the Spark parent. The Rust test forces a one-block score grid and ranks exactly representable keys to cover tie handling and partial final pools. The sampler, attention mask and context cap remain fixed in this ticket.

## L05. Check ordering, boundaries and speed after integration

At 21:48:57–21:49:07 UTC the [native tests](../scripts/05-test.txt.gz) completed. In the ticket scripts directory use `python3 05-reduce.py 05-test.txt.gz >05-summary.txt`. The [reduction](../scripts/05-summary.txt) checks the three clean Compute Sanitizer summaries, the rank and tail test, all five measured kernel symbols and 68 exact cases. The Rust suite passed all 16 tests. The 20 timing groups cross row counts 1, 4, 8, 16 with five lengths from 8,192 to 131,072.

| Kernel | Rows | Geometric speed ratio | Min | Max |
|---|---|---:|---:|---:|
| Refactored ordinary score | 1 | 1.0028 | 0.9890 | 1.0258 |
| Register score | 1 | 2.2963 | 1.4454 | 3.4334 |
| Refactored ordinary score | 4, 8, 16 | 1.0016 | 0.9774 | 1.0422 |
| Register score | 4, 8, 16 | 3.4172 | 1.5215 | 9.8967 |
| Ordered selection | 1 | 3.4927 | 2.8652 | 4.1759 |
| Ordered selection | 4, 8, 16 | 3.1127 | 2.6620 | 3.6380 |

At M=8, L=8,192 the score changed from 83.9040 to 10.3552 µs and selection from 20.8000 to 6.2464 µs. At M=8, L=131,072, score changed from 178.2720 to 116.9376 µs and selection from 98.4128 to 36.9696 µs. The empty-block reduction contributes most at low live length relative to graph capacity. These are indexer timings alone. Verify their whole-model impact separately using `06-context.sh` and `07-wave.sh` before deciding to retain the change.

## L06 · 2026-12-14 23:23:00–23:26:07 UTC · Compare the original structured request

`bash repo/$D/scripts/07-wave.sh` ran the same release ABBA procedure as [the DFlash ring study](../../GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/reference/02-experiment-log-and-numerical-results.md), using `hc38` as control and `score39` as treatment. Run the GB10-029 `06-analyze.py` on the decompressed [07-wave.txt.gz](../scripts/07-wave.txt.gz) and write [07-summary.txt](../scripts/07-summary.txt). All four 150-input, 8,192-output requests and response hashes matched. Each had 130 complete objects. The rates include the duration of the HTTP request, using 8,191 generated intervals.

| Order | Control | Indexer | Relative change |
|---|---:|---:|---:|
| A1 then B1 | 278.682586 | 331.274938 | +18.871775% |
| B2 then A2 | 329.478810 | 330.763210 | +0.389828% |

The average of the two rates per side gives 304.080698 versus 331.019074, +8.858956%. A1 took 81 s including startup and warmup compared with approximately 35 s on each other launch. Its measured request also took longer than A2 on the identical binary. Do not assign all the average difference to the kernel. Enqueued [08-reverse.sh](../scripts/08-reverse.sh) at 23:31 UTC with the order reversed. [08-pool.py](../scripts/08-pool.py) accepts two complete reductions, checks request and answer hashes, binary identities and order, then reports the harmonic mean for each build (equal token counts) and the median paired change. A negative probe giving it the initial report twice was rejected. No cold run is discarded.

## L07 · 23:26:07–23:38:53 UTC · Verify AIME-15 with graph capture and a larger history

Execute `bash repo/$D/scripts/06-context.sh` and then `python3 06-compare.py 06-context.txt.gz >06-summary.txt` in this ticket's scripts directory. [Raw token arrays and clock](../scripts/06-context.txt.gz), [checked summary](../scripts/06-summary.txt). Context allocation 131,072, chunk 4,096, seed 7968175640111700217, prompt 305 tokens. Eager used 4,096 generated tokens. The production graph series used 16,384. Controls and treatment had the same HC code. The measured rows filled the complete cap. The first reduction failed at line 32 because it applied that same requirement to an unmeasured eight-token warmup. Every warmup actually generated `[19,17]` then stopped at ID 248046. Applied the existing GB10-033 stop-aware validation to warmup, retaining the expected cap, positive output length, exact prompt, output IDs, stop ID and round counts. Measured rows still require every output position.

| Trial | Elapsed seconds | Measured intervals | Verification rounds | Accepted / drafted |
|---|---:|---:|---:|---:|
| Eager A1 | 53.293447730 | 4,095 | 1,344 | 2,751 / 7,579 |
| Eager B1 | 35.990077398 | 4,095 | 1,344 | 2,751 / 7,579 |
| Graph A1 | 166.221408923 | 16,383 | 5,195 | 11,189 / 30,788 |
| Graph B1 | 145.994282137 | 16,383 | 5,195 | 11,189 / 30,788 |
| Graph B2 | 146.700016218 | 16,383 | 5,195 | 11,189 / 30,788 |
| Graph A2 | 156.256544881 | 16,383 | 5,195 | 11,189 / 30,788 |

The graph arms agree at every output ID. Both eager arms match the first 4,096 graph IDs. At identical speculative work the graph rate was 101.606946 versus 111.946151 intervals/s pooled, +10.175687%, with pairs +13.854739% and +6.514334%. Use `RATE` for these figures. The intermediate `MEASURE wall_tps` uses all outputs, including the first. The eager rate was 76.838714 versus 113.781361, +48.078169% in a single pair. In that pair the first prompt prefill alone took 1.075849 s versus 0.151646 s. The graph comparison is better replicated. [The long profile](../../GB10-042--profile-long-qwen4-reasoning-on-dgx-spark/reference/02-experiment-log-and-numerical-results.md) separately tests whether the result survives 65,536 generated tokens.

## L08 · December 14 23:59:15–December 15 00:01:45 UTC · Invert the structured request experiment

Use [08-reverse.sh](../scripts/08-reverse.sh) with the L06 launch procedure. The candidate now occupies positions one and four in the second wave. Recreate the reduction in this ticket's scripts directory.

```sh
gzip -dc 08-reverse.txt.gz >08-reverse.txt
python3 ../../GB10-029--*/scripts/06-analyze.py 08-reverse.txt >08-summary.txt
python3 08-pool.py 07-summary.txt 08-summary.txt >08-pooled.txt
```

[Raw run](../scripts/08-reverse.txt.gz), [series](../scripts/08-summary.txt), [pooled result](../scripts/08-pooled.txt). The SHA-256 before compression was `b6526a1c943457aa4959b1ed80a595d956ba330c104b2901cb93f1923b638824`. All eight responses had 130 complete objects, 150 prompt tokens, 8,192 output tokens and the same answer hash. The numerator in the rate is 8,191 intervals per request. Both series used the same two executable digests. In the standalone reduction the A label means the build launched first. The pooled reducer follows the build identity through both orders.

| First launch in pair | Control intervals/s | Candidate intervals/s | Change |
| --- | ---: | ---: | ---: |
| Control | 278.682586 | 331.274938 | +18.871775% |
| Candidate | 329.478810 | 330.763210 | +0.389828% |
| Candidate | 320.654541 | 274.085643 | −14.523075% |
| Control | 321.346564 | 320.613141 | −0.228234% |

Total intervals divided by total wall time gives 311.188767 versus 312.268972, **+0.347122%**. The median of the four paired changes is +0.080797%. The slower first launch follows position across both orders. Both extreme changes count. This is an inconclusive difference on a highly repetitive 8,192-token HTTP request. The large gain observed in L07 is for AIME-15, at a different generation length, acceptance distribution and measurement boundary. The combined experiment does not identify which of those differences matters most. Keep the bounded score and selection changes for the replicated longer run. Test transfer to the full suite separately.
