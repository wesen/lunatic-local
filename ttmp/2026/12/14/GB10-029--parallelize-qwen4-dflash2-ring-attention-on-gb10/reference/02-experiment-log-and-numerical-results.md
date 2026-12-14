---
Title: Experiment log and numerical results
Ticket: GB10-029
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
LastUpdated: 2026-12-14T00:27:40.373125291-05:00
WhatFor: ""
WhenToUse: ""
---

# Causal DFlash2 attention at full window on sm_121a

The benchmark host, scratch root, driver and weights are as recorded by GB10-002 and GB10-011. Commands below are from the scratch parent. The script paths are relative to this ticket's `scripts` directory. Use an isolated tree with `.probe-root`, `penalty` in the original test. The first three kernels include the original `qwen4_dflash2.cu` from before `0caab80`. Preserve the same tree throughout the generated benchmark steps. All UTC times below are on 2026-12-14.

## K01 · 05:32:14–05:32:56 · Establish the launch and split the key range

Run `bash <scripts>/00-probe.sh penalty`. The minimal [driver probe](../scripts/00-launch.cu) linked the existing entry point directly under NVCC 13.0.88. [Attributes](../scripts/00-probe.txt) show architecture 121, 39 registers per thread, zero static shared memory. The production grid is two KV heads by eight query positions, with eight warps per block. Each warp processes a whole query.

[01-run.sh](../scripts/01-run.sh) builds [01-bench.cu](../scripts/01-bench.cu) and [01-split.cuh](../scripts/01-split.cuh). Generate BF16 queries, historical and current keys and values from a standard normal with MT19937 seed 20260811. Use identical input arrays throughout. The independent scalar reference evaluates the complete score and exponential in double precision. Use one validation launch, copy 16,384 outputs to host, then time nine groups of 32 identical launches using CUDA events. The groups put even the 4 µs kernels above 100 µs per interval and expose individual timing variation. The recorded median is the fifth ordered group divided by 32. GPU-only times exclude copies. These are warm, repeated arrays.

[Result table](../scripts/01-split.txt). At position 2,048 the baseline took 684.469 µs. Lanes × independent groups 32×4, 32×8, 32×16 took 255.751, 137.452, 110.855 µs. For 16×8, 16×16, 16×32 the measurements were 145.477, 94.937, 136.155. The eight-lane candidates 8×16 and 8×32 took 184.782 and 174.124. Keep sixteen lanes. This gives eight BF16 elements in each contiguous per-lane load.

## K02 · 05:34:47–05:35:44 · Vector loads and sharing

Run [02-vector.sh](../scripts/02-vector.sh) and then [03-unroll.sh](../scripts/03-unroll.sh) with the same `penalty` argument. The second consumes the generated `02-bench.cu`. [Vector code](../scripts/02-vector.cuh) uses a 128-bit load per lane and shares KV across adjacent query heads. [Vector trials](../scripts/02-vector.txt) show 55.401 µs for 32 groups with one query, 49.260 for 32 groups with two, 59.431 for 16 groups with two and 59.116 for 16 groups with four at 2,048. Use larger groups only if they improve elapsed time. [Unroll trials](../scripts/03-unroll.txt) with 16 groups and two queries yield 59.434, 52.843 and 48.453 µs for factors one, two and four. With 32 groups and two queries they yield 49.524, 55.645 and 51.310 µs. The selected configuration uses 83 registers, 16,768 bytes shared and no reported local memory. The old kernel uses 39 registers. Compare the following values within the same final run.

| Context before block | Old µs | New µs | BF16 elements differing / 16,384 | New maximum absolute error vs double |
|---:|---:|---:|---:|---:|
| 0 | 4.719 | 4.111 | 0 | 0.00758360817 |
| 150 | 54.988 | 8.010 | 5 | 0.0016346924 |
| 1024 | 342.820 | 26.636 | 6 | 0.000487754808 |
| 2047 | 686.300 | 48.376 | 6 | 0.000280945347 |
| 2048 | 686.714 | 48.453 | 14 | 0.000333505594 |
| 8342 | 685.965 | 48.097 | 12 | 0.000464159623 |

The last context is the 150-token input plus 8,192 generated positions. At position 2,048 the old maximum absolute error was also 0.000333505594. This is draft attention and the changed order of additions can affect proposals.

## K03 · 05:36:57–05:42:11 · Integrate and compare the complete model

Commit `0caab80` integrates the variant on the causal, 16-query-head, two-KV-head, 128-component, 2,048-window sm_121a route. The original entry remains the generic route. Use [the recorded runner generator](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-build.sh) with `penalty ring`. [Build and hashes](../scripts/05-build.txt). Use [the direct comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-compare.sh) first with `ring --iters 512 --penalty` and then `ring --iters 8192 --solo --penalty`. The two logs preserve the [short matrix](../scripts/05-mixed.txt) and [long comparison](../scripts/05-long.txt). Run `bash 05-summary.sh` from scripts. It calls GB10-020's ID comparator with GB10-027's original plain outputs. [Results](../scripts/05-summary.txt) show 8/8 short sequences and 2/2 long sequences including the prime agree with both local and earlier independent plain decoding.

The first 512 JSONL tokens ran at 172.582 vs 179.169 tokens/s before, a negative result on this pair. The full output ran at 206.883 vs 180.308. The earlier large run took 940 rounds, 7,258 accepted and 12,928 proposed. The candidate took 939, 7,259 and 12,929. The direct runs span different machine conditions. K05 repeats with production binaries. [GB10-028 V04](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/reference/02-experiment-log-and-numerical-results.md) records the changed kernel costs inside actual graphs.

## K04 · 05:42:11–05:42:21 · Kernel correctness and memory checks

Run [04-test.sh](../scripts/04-test.sh) against `penalty`. See [04-test.txt](../scripts/04-test.txt). All 13 GPU-required tests passed. The new fixture swaps physical slots and includes one empty and one full ring. Cold keys and high-score keys yield a closed-form expectation that changes when an overwritten key is erroneously included. Allow one positive BF16 encoding step where rounding a mean near a midpoint may choose either neighbor. Compute Sanitizer memcheck, racecheck and synccheck on the targeted test reported zero errors and zero hazards. This checks the isolated kernel. It does not certify concurrent service state management.

## K05 · 05:38:23–05:54:26 and 15:26:09–15:29:29 · Release server

Build using [the locked six-binary release script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/04-release.sh) with `flash29`. [Build manifest](../scripts/06-release.txt). Run `bash <scripts>/06-abba.sh sampled flash29` from the parent directory. Each [trial](../scripts/06-abba.sh) starts a fresh single-slot service with a 16,384-token context, sends the short identical warm-up then one timed 8,192-token response. [Raw responses](../scripts/06-abba.txt) include seed, history, usage and hashes. Run `python3 06-analyze.py 06-abba.txt`. [Reducer](../scripts/06-analyze.py) checks ABBA order, build identity, request, answer, prompt count, cap and the GB10-022 measurement invariants. [Summary](../scripts/06-summary.txt).

| Build | First rate | Second rate | Median rate | Aggregate CPU busy |
|---|---:|---:|---:|---|
| sampled, `d439739` | 196.793559 | 199.934851 | 198.364205 | 5.511%, 6.673% |
| flash29, `0caab80` | 225.970426 | 226.328690 | 226.149558 | 5.248%, 5.452% |

Rates are 8,191 divided by the client wave duration in seconds. The gain is 14.0072% with paired ratios 1.14826 and 1.13201. All four histories use 150 prompt tokens. All four output digests are `b5c9e22257e02fd5907b07fff4047ebafa82abdcad2678d9999dd98061f2245e`. The builds also differ by the bounded candidate-staging refinement `c0c10d9`. Attribute this effect to the release pair. Use K02 and the matched GB10-028 traces to isolate the attention effect. An earlier unpaired measurement at different load gave 182.645. The interleaved comparison in this table supersedes that as a control.

## K06 · 15:42 UTC · Render the comparison

A minimal import reported Matplotlib 3.9.2. Run `MPLCONFIGDIR=/tmp/gb10-mpl python3 07-figure.py` in scripts. The [article figure](../scripts/gb10-029-draft-window.png) uses the two final kernel series and four service measurements. I checked its axes, labels, legend and rate annotations against K02 and K05.
