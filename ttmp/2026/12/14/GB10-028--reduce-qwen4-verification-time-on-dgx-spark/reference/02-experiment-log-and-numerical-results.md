---
Title: Experiment log and numerical results
Ticket: GB10-028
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
LastUpdated: 2026-12-14T00:17:12.666330751-05:00
WhatFor: ""
WhenToUse: ""
---

# Native Qwen4 verification on one DGX Spark

## V01 · 2026-12-14 05:18:37–05:19:03 UTC · Build a one-sided measurement

The latest corrected verdict before optimizing is in [GB10-027 QSA04](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-public.txt). Use the same device and `penalty` sandbox. Preserve its GB10-027 generated client and the warmed weight files. The first build script copied the earlier harness onto its own executing file, which gave `arams}.rs: command not found` in [00-collision.txt](../scripts/00-collision.txt). The corrected [00-build.sh](../scripts/00-build.sh) assigns the copy a separate name, `00-harness.sh`, replaces only the temporary client in the experiment tree and restores the runner on exit. It records width, output count, position and attention regime at every round. It omits the second model load and plain pass for profiling. The first [build](../scripts/00-build.txt) used `bash …/00-build.sh penalty base`, subsequent instrumentation used `penalty ring`. Hash the generated client rather than assuming two unrelated probes perform the same work.

## V02 · 05:24:17–05:25:18 UTC · Attribute graph time

Launch [01-profile.sh](../scripts/01-profile.sh) with `base` in the GB10-002 root. Supply [02-extract.py](../scripts/02-extract.py) alongside the script. Nsight Systems 2025.3.2 records individual CUDA graph nodes. The profile contains a short prime, the public JSONL input limited to 2,304 outputs and the mixed greedy, seeded and interruption controls from GB10-027. The JSONL limit crosses the 2,048 attention budget by at least a 256-token interval. The full SQLite file is retained on the machine in `runs/base`. Its SHA-256 is in [the log](../scripts/01-profile.txt). [Kernel totals](../scripts/runs/base/summary.csv) include initialization and prefill. Use the smaller [graph-only export](../scripts/base.json.gz) for the following figures.

The extractor groups nodes by correlation ID, requires one acceptance and one selector walk in each graph, then checks round counts, sums of accepted positions and proposal totals. It reconstructs each graph width from the hyper-connection grid dimensions. The result has 567 matched graphs and 516,329 nodes. The JSONL sequence used 269 rounds. Run `python3 03-account.py base.json.gz` in scripts. [03-account.py](../scripts/03-account.py) associates the final projection before acceptance with the target LM head. Draft computation starts at block initialization. The first kernel to occupy an interval receives the time charge. Gaps count once. Overlap is reported separately and excluded from the sum. The output is a time attribution under this convention. It is insufficient to predict exact savings when one overlapping kernel changes.

[03-base.txt](../scripts/03-base.txt) gives 42.9372 ms per structured round. Expert gate and up projection consumed 11.9888 ms, down 5.8561 ms, other target GEMMs 7.6809 ms, hyper-connections 3.9676 ms, draft ring attention 3.7745 ms, LM head 2.3273 ms and target sampling 0.1734 ms. The full-window subset of 40 width-16 rounds shows 6.2331 ms of ring attention per iteration. Each sample launch was around four tenths of one percent of the entire round. The attention time grows with the window, so the full-length run is a separate experiment.

## V03 · 05:42:21–05:42:56 UTC · Trace actual expert selections

Apply `0caab80` and [04-routes.sh](../scripts/04-routes.sh) with `penalty`. [04-routing.py](../scripts/04-routing.py) adds 40 rows of 129 words to the temporary scratch. Each layer copies its packed descriptor count and eight chosen IDs per verified token into a different row. The copies use the existing device-to-device API so capture and replay include them. The loop writes these rows after synchronization. This diagnostic adds 80 copies per round and explicit file output. Its wall time is unsuitable for a speed comparison.

[04-routes.txt](../scripts/04-routes.txt) links block histories and accepted token counts to the [compressed little-endian routing data](../scripts/routes.bin.gz). The raw data SHA-256 is `b747a68a9ffddd01005d72c303d55faa71b9cc3aaeca32fc7997f2a4624c598d`. The first word in each row equals the sum over experts of `ceil(count / 8)`. Verify this from the selected IDs before using any bandwidth estimate. The first pass [04-first-pass.txt](../scripts/04-first-pass.txt) has just the counts because the matching new graph export was still being generated.

## V04 · 05:42:56–05:43:39 UTC · Repeat the profile after changing the drafter

Repeat V01 and V02 with `ring` instead of `base`. See [build](../scripts/04-build.txt), [application and extraction output](../scripts/04-profile.txt), [kernel summary](../scripts/runs/ring/summary.csv), [node export](../scripts/ring.json.gz) and [reduction](../scripts/04-ring.txt). There were 566 graphs and 515,420 kernel nodes. On the JSONL prompt, graph span averaged 40.1222 ms over 268 rounds. Average draft attention fell to 0.2068 ms. The 40 wide rounds past the boundary fell from 6.2331 to 0.3346 ms for that component. End-to-end decode rate under profiling changed from 177.214782 to 212.301962 tokens/s. Use GB10-029 for production timings.

After obtaining both exports, run `python3 04-analyze.py`. The initial key used upper-case Python Boolean strings while Rust printed lower case. It failed the group-count assertion. The [corrected reducer](../scripts/04-analyze.py) checks case, width, regime, round count and ordered produced lengths. It also recognizes the new ring symbol in the component breakdown. In the archived kernel summaries, a trailing space after the Nsight processing line and the final blank line were trimmed. Original digests for base and ring were `424a8422f337d295f132c0021102a3e10a72b7d93a925a04b581e4a290de7ab4` and `d16eb5ad744d2b852a334816e149a0b1dc24bdcf04979990ea22febdafe3f3ef`.

[Results](../scripts/04-account.txt) assume one logical load of the gate, up and down NVFP4 codes and scales per descriptor. Each uses one half byte per weight plus one scale byte per 16 weights. These figures exclude activations, intermediate values, the shared expert, outer scales and cache hits. A descriptor across all 40 layers has a logical volume of `40 × 3 × 2048 × 512 × 9/16 = 70,778,880` bytes. This is a logical byte estimate. Measuring physical traffic would require hardware counters.

| JSONL width and context | Rounds | Descriptors per layer | Unique experts | Experts on committed prefix | GB / graph | W13+W2 ms | Logical GB/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 8 dense | 47 | 36.7383 | 36.7383 | 26.9245 | 2.6003 | 12.6482 | 205.586 |
| 8 indexed | 8 | 37.6063 | 37.6063 | 16.4188 | 2.6617 | 12.9241 | 205.952 |
| 16 dense | 172 | 58.0698 | 57.0160 | 39.6565 | 4.1101 | 19.5004 | 210.771 |
| 16 indexed | 40 | 58.4563 | 57.5531 | 39.9175 | 4.1375 | 19.8176 | 208.778 |

The draft-only and value reductions run in separate invocations. The same wide block would need fewer distinct experts if the exact accepted prefix were known in advance. The server does not have that information. This is the motivation for GB10-030.

## V05 · 05:43:39–05:45:23 UTC · Limit verification to eight rows

Run [05-width.sh](../scripts/05-width.sh) with `ring`. The first invocation sets `Q4_NO_W16=1`. The second clears it. Both retain the ordinary choice of short rounds. The ordering is fixed, with one measurement each. [The transcript](../scripts/05-width.txt) includes every width, accepted length and ID list. Use GB10-030 `01-reduce.py` with the trace path and the controls from its first experiment. [The reduction](../scripts/05-compare.txt) checks both outputs against the independent GB10-027 plain 8,192-token response.

| Maximum width | Rounds | Accepted / proposed | Delivered after prefill per round | ms / round | Decode tokens/s |
|---|---:|---:|---:|---:|---:|
| 8 | 1336 | 6,862 / 9,348 | 6.131 | 33.145 | 184.976437 |
| 16 | 939 | 7,259 / 12,929 | 8.723 | 40.218 | 216.897617 |

The output cap truncates the final round. The acceptance statistics include GPU-produced tokens past the cap. Throughput uses exactly 8,191 delivered tokens. Limiting width saved 7.07 ms per round but increased the number of rounds by 397. Both sequences agree with the ordinary target. This rejects a global reduction of the width limit on this workload.

## V06 · 2026-12-14 15:37 UTC · Compare service and kernel costs

At repository root run `python3 <ticket>/scripts/06-budget.py ../ninfer` where the second path contains the upstream Git objects. See [the calculation](../scripts/06-budget.py), [recorded source hashes and rates](../scripts/06-budget.txt) and [the public Qwen4 report](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md). The selected directories are identical at the measured revision `c64a4600f` and local tip `dc60e8e94`. At B=1, T=8, `NINFER_TARGET_SPARK`, [the causal window planner](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/softmax_attention/sliding_window/plan.cpp#L67-L111) selects 32 keys, 24 splits per KV head and one reduction warp. Compare our direct implementation handling one pair of queries and one position per CTA with a single-stage reduction in GB10-029. The window, head sizes and sharing ratio agree. Neither schedule implies matching numeric reductions.

At T=8 with eight distinct top selections per token the router emits 64 assignments. [The upstream specialized header](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.h#L15-L27) allocates jobs for 16 columns and enables four-bit input storage from 16 tokens under a compatible policy. [The grouped implementation](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.cu#L419-L483) publishes the count and assignment offsets in one CTA at this size. A gate and a down projection consume these grouped rows. It has both A16 and A4 paths. The eight-row case uses the former. Our M8/SIMT and matrix kernels also group by expert but use eight-row descriptors and the project's activation quantization. These observations are source analysis. We have no matching physical traffic data for the upstream run.

The 8,191-token wave over 32.72 s gives 250.3362 tokens/s and 7.0795 per step, consistent with the reported 251.3 steady-state rate when accounting for timing boundaries and rounded 28.19 ms steps. At 939 steps, the entire time allowance is 34.8456 ms/step. In the 40.218 ms local direct measurement that calls for 10.0680 delivered per step. The difference between our routed-tile time and a simple 235.77 GB/s streaming model is 2.07–2.27 ms for wide steps. That model omits caching and non-weight traffic and cannot bound total speed. The measured deficit was 5.37 ms at fixed round count. A strategy that raises delivered tokens at unchanged cost therefore warranted a separate test in GB10-030.

The published build used driver 615.71.09, CUDA 13.4, a device PLE table, a packed model and an optimized Q4 head. Our Spark runs driver 580.178.04, CUDA 13.0 and the native target/drafter dependencies in GB10-011. Neither response identity nor identical binary settings is claimed across projects. The same server fixture and request settings are checked in GB10-022.
