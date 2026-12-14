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
