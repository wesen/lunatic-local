---
Title: Experiment logbook and numerical results
Ticket: GB10-001
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/07-results.txt
      Note: Three expert sweeps
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/11-results.txt
      Note: Profile and stream records
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/20-results.txt
      Note: Kernel stress and ablation records
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/21-results.txt
      Note: Clean validation
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-13T18:46:29.38735297-05:00
WhatFor: ""
WhenToUse: ""
---

# GB10 experimental record

**Opened 2026-12-13.** This is the running notebook for GB10-001. Entries E01–E12 were reconstructed from this session's command outputs and preserved data on the same day. They are retrospective, not preregistered. Numbering follows dependencies. The build, profiling and exploratory trials sometimes overlapped. Exact per-command wall-clock start times were not recorded. Latencies retain the precision printed by each tool. The [diary](01-investigation-diary.md) covers the decisions. The [guide](../analysis/01-tuning-lunatic-local-on-dgx-spark.md) teaches the architecture.

**Update rule.** Append one entry when a run completes, before drawing a conclusion from the next run. Preserve older results, including failures. Give a new run a new result file. Link corrections to the original entry. Do not pool different host profiles, contexts, prompts or tracing modes. Record revision, checkpoint hashes, launch configuration, control, variable, measurement boundary, raw observations, uncertainty and the decision that follows. The working form is at the end.

## E01 · 2026-12-13 · Identity and setup

**Question.** Can the checkout under study run natively on the requested host? The local and remote commits both resolved to `3b3fc97b35c64f1d2980006cc24f518d61032932`. Version 0.4.5. Hardware and tools reported Linux AArch64, NVIDIA GB10, compute capability 12.1, driver 580.178.04, CUDA 13.0.88, Nsight Systems 2025.3.2.474, Rust 1.100.0, tmux 3.4. GPU utilization was 0% at the first query. The machine was not reserved. No frequency or power lock was applied. Host-side compilation continued during the early experiments. The release rerun was after compilation.

**Inputs.** The machine had the unmodified native checkpoint at `/home/manuel/data/inkling/models/Inkling-2-Mini`. [24-results.txt](../scripts/24-results.txt) records SHA-256 for the actual configuration, index, 19 GB tensor file, MTP file, tokenizer, public prompt script and release executables. Hashes were taken retrospectively with [24-fingerprint.sh](../scripts/24-fingerprint.sh) and `sha256sum ref.py repo/target/release/{perf_inkling,lunatic-local}`. No copy of any checkpoint is committed.

**Reproduction from a clean scratch directory.** Put the contents of the ticket's `scripts/` directly in this directory on the Spark. The original scratch path was `/tmp/lunatic-gb10.owaSPL0F`. Run long commands inside tmux. Use the commands below sequentially so independent workloads do not contend. The scripts use the machine's explicit Cargo, NVCC and model locations. The original local header generator used rustc 1.88.0. The remote Cargo build regenerated the same tables from source.

```bash
tmux new-session -s gb10-replay
export PATH="$HOME/.cargo/bin:$PATH"
git clone https://github.com/lunaroute/lunatic-local.git repo
git -C repo checkout --detach 3b3fc97b35c64f1d2980006cc24f518d61032932
cp -R repo/crates/cuda/cu .
(cd repo && bash ../01-tables.sh) > cu/qsc_tables.cuh
bash 03-compile.sh > build.log 2>&1
bash 00-build.sh
bash 24-fingerprint.sh
```

The historical checkout was a depth-one clone when HEAD matched this SHA. The explicit checkout above avoids drift. `00-build.sh` applies the port once. Run `22-release.sh` before modifying the tree if reproducing E13. Run E11 last in the instrumented clone. E12 uses a clean clone. For E05 the results shown first come from a standalone `./bench` replay after E07. Run the server only with the loopback port free.

## E02 · Target selection and module load

**Hypothesis.** The existing SM120 kernels need a native tag, without replacing their arithmetic. [01-tables.sh](../scripts/01-tables.sh) executes the real Rust table generator with a fresh output directory. [02-probe.cu](../scripts/02-probe.cu) uses `cudaGetDeviceProperties` and `cuModuleLoad`. [03-compile.sh](../scripts/03-compile.sh) varies only the architecture tag on the MoE translation unit, then builds all units for 121a.

| Target | Compiler | Loader |
|---|---|---|
| sm_121 | ptxas rejected E2M1 conversion | No image |
| sm_120a | Compiled MoE | CUDA_ERROR_NO_BINARY_FOR_GPU |
| sm_121a | Compiled MoE and full set | CUDA_SUCCESS for 14/14 |

The [diagnostic extract](../scripts/03-results.txt) retains the first assembler failure and every load result. Device values were 48 SM, L2 25,165,824 B, opt-in shared 101,376 B/block, shared 102,400 B/SM, 1,536 threads/SM, 256-bit interface, integrated flag 1. The probe prints each module's status even if one fails. Inspect the rows, not just the process exit.

**Decision.** Apply [00-sm121a.patch](../scripts/00-sm121a.patch) to `Sm::arch_name`. The earlier generic table name did not match the working image. [00-build.sh](../scripts/00-build.sh) used `CUDA_ARCHS=sm_121a`, `CARGO_PROFILE_DEV_DEBUG=0` and `CARGO_PROFILE_DEV_OPT_LEVEL=1`. That build finished in 24.68 seconds. CUDA remained at -O3. A release build was launched first but was still optimizing when the harness was initially called. That early call had no executable and produced no measurement.

## E03 · Native CLI baseline and timing boundaries

**Control.** `bash 04-run.sh baseline >dev.log 2>&1`. [04-run.sh](../scripts/04-run.sh) is the consolidated replay of the historical dev.sh, which replaced the target directory in the original release launcher. See [11-results.txt](../scripts/11-results.txt) for the original outputs. With the same 39-token rendered binary-search prompt, TP=1, context 32,768, chunk 4,096, FP8 inputs and KV, compare `--no-draft --iters 128` against `--iters 128`. Each invocation opens a new engine, warms on 24 generated tokens, resets and measures 128 tokens. `perf_inkling.rs` subtracts prefill from generation wall time and divides the full output length by that duration.

| Measurement | Plain | Adaptive DSpark |
|---|---:|---:|
| Load seconds | 17.74 | 19.16 |
| Prefill ms | 129.9 | 127.1 |
| Decode ms/token | 21.10 | 10.42 |
| Decode tok/s | 47.39 | 96.01 |
| Including prefill tok/s | 45.22 | 87.65 |

One observation per mode. The quotient 96.01 / 47.39 is 2.026. Acceptance was 98/177, 28 rounds, 1,331.1 ms in verification and 1.8 ms initial draft. The harness reports 4.50 tokens/round from (98+28)/28. The diagnostic prints 4.54 from (128−1)/28 because one terminal plain step is included. Width counts from 1 through 16 were `[0,2,1,1,1,3,12,5,0,0,0,0,0,0,1,2]`. The full cost vectors are retained. This run does not show that the token sequences agree.

**Prefill control.** The harness creates ID `371 + i % 100`, runs one untimed prefill, then averages three resets and prefills. At 512 tokens it took 208.11 ms or 2,460.27 tok/s. The 4,096-token follow-up in E07 took 1,209.77 ms or 3,385.77 tok/s. This synthetic input differs from natural language and does not measure network TTFT.

## E04 · Isolate the actual target graphs

**Method.** Run `bash 04-run.sh profile >ns.log 2>&1` then `python3 11-profile.py >timings.txt`. The script invokes `nsys profile -t cuda --sample=none --cpuctxsw=none --cuda-graph-trace=node` and exports SQLite using `nsys stats`. [11-profile.py](../scripts/11-profile.py) queries kernel records by correlation ID. It uses the independent round count in the log. [11-results.txt](../scripts/11-results.txt) preserves per-symbol aggregates and register and shared-memory counts. Trace databases are not in Git.

**Outcome.** Instrumented plain was 47.49 tok/s. DSpark was 87.90 tok/s with 27 rounds, 99 accepted of 175 drafted. Each of 127 plain graphs contained 674 nodes, no MTP nodes and 44 NVFP4 W13 kernels. Mean span 20.888252472440943 ms. Each of 27 pipelined graphs contained 742 nodes, 41 MTP nodes and 44 W13 kernels. Mean span 51.70456651851851 ms. W13/W2 respectively summed to 5.0230/2.5755 ms per plain graph and 19.5309/9.6625 ms per speculative graph. These are averages of node durations summed over visits. Their shares use summed duration as denominator. Kernel overlap precludes interpreting the sum as elapsed latency.

**Decision.** Investigate NVFP4 projections. Avoid extrapolating a speedup by subtracting a profiled interval from an unprofiled run.

## E05 · Eight-way synthetic expert sweep

**Control.** `bash 07-bench.sh` generates the variants, compiles and executes. The generic PTX failure and its recovery are in the diary. The authoritative run used `./bench >clean.log` after the other model workload ended. The first 33 lines of [07-results.txt](../scripts/07-results.txt) preserve every measured batch time and median. Two earlier diagnostic runs follow, marked in the file. The overlapping trial is excluded.

**Design.** [05-variants.py](../scripts/05-variants.py) extracts the original symbols and changes the grid mapping or selects the register path. [06-bench.cu](../scripts/06-bench.cu) uses deterministic codes, scale bytes 0x38, outer maxima and denominators 1, routing weight 0.125 and caps 4/25. Expert indices use a stride of 37 modulo 128, a permutation. Each sample rotates twice through all banks. Six sweeps alternate order. Each reported sample is an event interval divided by launches of the three-kernel sequence. Single-stream control reads 339.738624 MB, warms with 64 passes, then measures five groups of 16 passes. Rates were 238.66, 233.23, 236.88, 235.77, 235.77 GB/s.

**Medians in microseconds.** Bit 0 exchanges axes. Bit 1 selects direct loads with fixed K and unroll 3. Bit 2 selects 64 output rows. Headings are active groups, with P = 8 for G = 8 and P = 64 otherwise.

| ID | G=8 | G=16 | G=32 | G=64 |
|---:|---:|---:|---:|---:|
| 0 | 170.45 | 334.72 | 648.67 | 1272.10 |
| 1 | 170.69 | 335.40 | 648.93 | 1276.10 |
| 2 | 175.04 | 339.45 | 654.70 | 1280.54 |
| 3 | 172.40 | 337.00 | 650.05 | 1282.78 |
| 4 | 170.95 | 332.98 | 641.68 | 1266.52 |
| 5 | 170.61 | 335.19 | 649.62 | 1278.17 |
| 6 | 172.07 | 334.64 | 649.16 | 1274.29 |
| 7 | 171.95 | 335.95 | 646.11 | 1269.65 |

Each variant's output matched stock by byte comparison on bank zero. All outputs were finite and the buffer was not all zero. Stock effective rates were 210.22, 214.10, 220.96 and 225.34 GB/s. The formula is `G × 4478976 / (time_us × 1000)`. This is logical weight payload per elapsed time. ID 4 warranted an end-to-end check. No general winner emerged.


## E06 · Single-slot HTTP reproduction

**Hypothesis.** The stock tg128 result will differ from a three-workload streaming benchmark. Run `bash 09-serve.sh >http.log 2>&1` after verifying the machine can load the checkpoint. The `info` command opened a GGUF and failed on the native directory with “No such device (os error 19)”. The actual native harness had already succeeded. [09-serve.sh](../scripts/09-serve.sh) starts a loopback-only service on 18671, polls `/v1/models` and terminates its child on exit.

[08-stream.py](../scripts/08-stream.py) uses only the prompt literals from [the pinned public client](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py). One snow warm-up precedes three serial cycles of code, prose and math. Temperature 0, top_p 1, low reasoning, stream with usage, 160-token limit. The request includes ignore_eos. The server did not need to honor this extension since every measured request actually produced 160 tokens. No canary, vision or vLLM metrics probes. Decode = 159 / seconds between first and last nonempty text or reasoning delta.

| Run | Code tok/s · TTFT ms | Prose tok/s · TTFT ms | Math tok/s · TTFT ms |
|---|---:|---:|---:|
| 0 | 67.16 · 142.38 | 65.59 · 136.83 | 84.33 · 127.23 |
| 1 | 67.13 · 140.96 | 65.37 · 136.67 | 84.23 · 128.17 |
| 2 | 67.34 · 141.14 | 65.85 · 135.28 | 84.61 · 126.70 |

Median of the nine unrounded rates = 67.1619373481825. Every case produced the same digest on all three repetitions within this run. SHA-256 input was UTF-8 of reasoning, one zero byte and answer. See [11-results.txt](../scripts/11-results.txt) from “Stream columns” onward for hashes, delta counts, speculative histograms and per-round costs. The cases required 60, 67 and 48 rounds respectively, with acceptance of 99/247, 91/208 and 111/240. Neither a stable hash nor a similar rate establishes agreement across engines.

## E07 · Greedy sequence controls

**Question.** Does enabling DSpark keep every predicted token? Run `bash 10-checks.sh >checks.log 2>&1`. The harness generates up to 96 IDs per prompt, stops on EOS or 200010, drops the speculative engine, opens the plain engine and compares vectors. The five fixtures in `perf_inkling.rs:321–362` cover arithmetic, Python, TLS, Rust and storage. Read each cell as shared prefix length / plain length. The raw output includes the separate equality boolean and acceptance counts. The last three rows were collected in E08 and E09.

| Setting | Arithmetic | Python | TLS | Rust | Storage |
|---|---:|---:|---:|---:|---:|
| Initial | 34/34 | 96/96 | 1/77 | 96/96 | 26/96 |
| Repeat | 34/34 | 96/96 | 1/77 | 96/96 | 26/96 |
| INK_NO_PDL=1 | 34/34 | 96/96 | 1/77 | 96/96 | 26/96 |
| --kv-bf16 | 23/34 | 6/96 | 1/96 | 96/96 | 8/96 |
| Split 64 | 34/34 | 96/96 | 1/77 | 96/96 | 26/96 |
| Fixed verification | 34/34 | 96/96 | 1/77 | 96/96 | 26/96 |
| --bf16 --kv-bf16 | 1/34 | 15/96 | 19/95 | 93/96 | 4/96 |

[10-results.txt](../scripts/10-results.txt) and [20-results.txt](../scripts/20-results.txt) contain the runs after the initial baseline. The outcome was reproducible at the same prefix boundaries even when the scheduler selected different widths. Disabling PDL did not remove it. BF16 KV changed the plain reference sequence too. These experiments do not identify the first faulty tensor. No token dumps were captured by this built-in harness, so recovering the mismatching token IDs requires an instrumented rerun.

## E08 · Smaller tile in a full forward pass

**Intervention.** `bash 13-abba.sh >abba.log 2>&1` calls [12-split.py](../scripts/12-split.py) once in the disposable clone, builds once, then sets `GB10_SPLIT` to 0, 1, 1, 0. This private experiment flag is absent from the production checkout. The mode uses the original staged kernels with bit 8 and a 64-row grid for native 2304 × 1152 experts. Inline quantization remains off. The same binary, CLI prompt, --no-draft, --iters 128 and one slot apply to all four arms.

| Arm | Load s | Prefill ms | Decode tok/s | ms/tok | Overall tok/s |
|---|---:|---:|---:|---:|---:|
| A | 9.21 | 121.6 | 50.25 | 19.90 | 47.96 |
| B | 9.52 | 121.9 | 49.64 | 20.15 | 47.40 |
| B | 9.26 | 119.9 | 50.54 | 19.79 | 48.26 |
| A | 9.45 | 121.4 | 49.81 | 20.08 | 47.56 |

A mean 50.03 vs B mean 50.09 tok/s. Changes in the two order-balanced comparisons have opposite signs. This is insufficient evidence for a new default. The B parity run was 3/5. See the opening block of [20-results.txt](../scripts/20-results.txt).

## E09 · Precision and scheduler controls

`bash 14-precision.sh >precision.log 2>&1`, split off. Fixed verification with `INK_NO_ADAPTIVE_SPEC=1` agreed on 3/5. `--bf16 --kv-bf16` agreed on 0/5. The latter also disables adaptive verification and FP8 weight conversions. Native lower-precision experts remain. This combined intervention cannot isolate one numerical cause. See E07 for all shared-prefix counts and [20-results.txt](../scripts/20-results.txt) for acceptance denominators.

## E10 · A new two-group W2 kernel

**Hypothesis.** Sharing one W2 weight fragment across two sets of at most eight positions could save a redundant fetch. [16-pair.cu](../scripts/16-pair.cu) uses 128 threads, 64 rows per block and two FP32 accumulator sets. All positions choose the same eight distinct experts. `bash 17-pair.sh >pair.log 2>&1` generates the shared test helpers and builds the executable. Inputs rotate across 16 banks of eight experts. Each sample averages 64 launches and each arm appears six times in alternating order. Output buffers are poisoned first. The check compares every bank with production W2 and checks finiteness.

| Positions | Stock µs | Paired µs | Stock compact grid µs |
|---:|---:|---:|---:|
| 9 | 66.835 | 67.267 | 66.276 |
| 12 | 65.317 | 67.518 | 64.6845 |
| 16 | 59.1515 | 59.343 | 59.1425 |

These are medians of the printed samples in [20-results.txt](../scripts/20-results.txt), beginning at `width=9 variant=0`. The compact grid supplies the live count in advance, an oracle unavailable for a captured real launch. There was no median gain even on this favorable stress shape. The experiment changes both tile geometry and loading strategy, so it cannot prove a specific hardware cause.

## E11 · Count actual opportunities

**Question.** How often would a paired W2 kernel apply? Run `bash 19-routing.sh >route.log 2>&1` once after all timed runs in the disposable source tree. [18-routing.py](../scripts/18-routing.py) inserts a single-thread diagnostic per launch. [20-count.py](../scripts/20-count.py) counts adjacent same-expert records and checks that the routed counts and width histogram agree with the CPU. Use counts only. Device printing perturbs timings.

| Width | Visits | Groups | Second groups | Pairs |
|---:|---:|---:|---:|---:|
| 1 | 44 | 352 | 0 | 352 |
| 2 | 88 | 1116 | 0 | 1408 |
| 3 | 44 | 708 | 0 | 1056 |
| 4 | 44 | 850 | 0 | 1408 |
| 5 | 88 | 2066 | 0 | 3520 |
| 7 | 132 | 3870 | 0 | 7392 |
| 8 | 616 | 18824 | 0 | 39424 |
| 15 | 44 | 2074 | 62 | 5280 |
| 16 | 88 | 4147 | 162 | 11264 |
| Total | 1188 | 34007 | 224 | 71104 |

26 rounds, 100 accepted of 175 proposed, one terminal plain step. Each of the 27 passes accounted for 44 NVFP4 visits. 224 / 34007 = 0.6587% of logical W2 group reads. Earlier repeated reads may be L2 hits. The exact count trace is preserved in [20-routing-records.txt](../scripts/20-routing-records.txt). Recheck without the GPU in a fresh directory containing the scripts.

```bash
grep '^\[spec\]' 20-routing-records.txt > counts.txt
grep '^ROUTE ' 20-routing-records.txt > routes.txt
python3 20-count.py
```

## E12 · Packaging controls vs numerical tests

`bash 15-tests.sh` tested the Spark-only build with the split experiment present but off. The 14 smoke tests gave 11 pass and 3 fail. Two require the primary architecture to be sm_120a and one requires the embedded sm_86 table. The MTP and runner suites passed 11/11 and 7/7. The exact panics are retained in [20-results.txt](../scripts/20-results.txt).

`bash 21-validate.sh` cloned a fresh copy of the original commit, applied only the port and set `CUDA_ARCHS=sm_120a,sm_86,sm_121a`. The same suites passed 14/14, 11/11 and 7/7 in 1.93, 5.54 and 11.55 s, respectively. [21-results.txt](../scripts/21-results.txt) lists each test. The test names do not establish that an external race checker was run. The real checkpoint discrepancies remain independent of these tests.


## E13 · 2026-12-13 · Native release rerun

**Reason.** The original optimized build finished in 16m 11s. Rust had already started optimizing the original CUDA crate before the experimental edits. The release executables were built separately from the dev experiments. [22-release.sh](../scripts/22-release.sh) records how to reproduce the build from a clean port. The actual build ran first, and [23-release-run.sh](../scripts/23-release-run.sh) ran after fingerprinting. The latter substitutes only the binary directory in the baseline and service commands. The joined results are in [23-results.txt](../scripts/23-results.txt). These observations stand on their own because graph warm-up and subsequent schedules varied across processes.

| Release CLI | Plain | DSpark |
|---|---:|---:|
| Load s | 9.53 | 11.54 |
| Prefill ms | 124.4 | 126.5 |
| Decode tok/s | 48.74 | 99.27 |
| ms/token | 20.52 | 10.07 |
| Including prefill tok/s | 46.54 | 90.40 |

100/180 accepted, 26 rounds, 4.85 mean emitted per speculative round, verification 1,287.3 ms and initial draft 1.8 ms. Prefill pp512 was 2,451.43 tok/s or 208.86 ms. Parity remained 3/5 with shared prefixes 34/34, 96/96, 1/77, 96/96 and 26/96.

| Repeat | Code tok/s · TTFT ms | Prose tok/s · TTFT ms | Math tok/s · TTFT ms |
|---|---:|---:|---:|
| 0 | 67.14 · 138.80 | 69.19 · 135.63 | 84.77 · 124.84 |
| 1 | 67.25 · 138.36 | 68.43 · 136.17 | 84.47 · 126.48 |
| 2 | 66.99 · 139.46 | 68.76 · 136.54 | 84.96 · 124.86 |

All nine HTTP responses produced 160 tokens. Median 68.75674973716765 tok/s. Code, prose and math took 61, 63 and 49 rounds. Each case's digest was stable over three repeats. Compared with E06, the prose digest changed from `ee01928d…` to `650d4544…`, while the other two matched. Scheduling and host profile changed together. These measurements cannot attribute the difference to compiler optimization. The next control uses the same release client and server without the draft.


## E14 · 2026-12-13 · Matched plain release HTTP control

**Hypothesis.** The HTTP throughput gain may be smaller than tg128 and the generated text may differ. Run `bash 25-plain-http.sh >plain-http.txt 2>&1`. [25-plain-http.sh](../scripts/25-plain-http.sh) selects the release binary and adds `--no-draft` to the service in E13. Same three prompt literals, client, order, warm-up, capacity, token limit and hash function. The plain server was launched separately after the DSpark service had stopped. These were two sequential runs, not a randomized interleaving.

| Repeat | Code tok/s · TTFT ms | Prose tok/s · TTFT ms | Math tok/s · TTFT ms |
|---|---:|---:|---:|
| 0 | 48.73 · 140.07 | 48.69 · 134.70 | 49.17 · 125.84 |
| 1 | 48.93 · 139.22 | 48.91 · 134.31 | 49.11 · 126.11 |
| 2 | 48.90 · 137.78 | 49.18 · 133.23 | 48.89 · 124.97 |

Median 48.91457763095487 tok/s. The E13/E14 median ratio is 1.406. All nine requests completed 160 tokens. Every case repeated its own digest three times. **None of the three case digests matched the corresponding DSpark digest.** This shows different rendered outputs under this protocol. The recorded hashes alone cannot identify the differing IDs, determine which answer was better or isolate the first numerical cause. The rate ratio is descriptive and must not be advertised as an exact-output speedup. See [25-results.txt](../scripts/25-results.txt) and [23-results.txt](../scripts/23-results.txt).

## E15 · Published results and a check of the optimization history

**Question.** Which public benchmarks match the input, and where does the reported acceleration come from? This is a retrospective comparison using E13 and E14. No new GPU run. Compare the [public client and results](https://github.com/sxuff/inkling-2-mini-spark) with the local per-case medians of three 160-token streams. The last column is the median of all nine requests, in tok/s.

| System | Code | Prose | Math | Overall |
|---|---:|---:|---:|---:|
| E14 plain | 48.90 | 48.91 | 49.11 | 48.91 |
| E13 DSpark | 67.14 | 68.76 | 84.77 | 68.76 |
| Published vLLM INT8 DSpark | 73.36 | 45.57 | 66.69 | 66.69 |
| Published vLLM DFlash2 | 83.34 | 60.38 | 83.92 | 83.34 |

The largest gap relative to DFlash2 on these three prompts is code, 16.20 tok/s. The other two local medians were higher. This is one prompt per category. Output identity across engines was not established. The public server used 262K capacity. Ours used 32K. See [source notes](../sources/01-spark-sources.md) for comparisons using other methods.

**History check.** Run `git show -s --format=%B 1a09a7c`, `git show -s --format=%B 3637920` and `git show -s --format=%B 1565187`. Compare the [project benchmark table](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/README.md#L275-L305) with the [phase notes](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/docs/superpowers/specs/2026-12-07-inkling2-sm120-phase5-9-architecture-and-benchmarks.md). On the 5090 their plain comparison is 222.3 / 128.82 = 1.73×. Their own low-end speculative result relative to their own plain figure is 571.9 / 222.3 = 2.57×. Multiplying describes the two ratios, not an attribution to independent optimizations. The engines use different harnesses and numerical choices. The quoted 1,001.2 tok/s covers just the latter half of one Rust output with a positive acceptance margin. The full request was 700.7 with margin or 568.5 at zero margin.

**Code beats shorthand.** The phase notes describe multiplicative ASCII weighting. The actual scorer at `crates/cuda/src/mtp.rs:196–227` adds an ASCII bonus (default 1.10) to the row norm and other terms when constructing the list. Likewise the 5090 side-stream prefetch has a 32 MiB L2 gate at `runner.rs:1469`, so that default is off on our 24 MiB device. Preserve the numerical baseline before testing policy changes.

## E16 · 2026-12-13 · Check the round cost model against the release logs

**Hypothesis.** If startup replay times describe the observed widths well, multiplying each time by its observed frequency should approximate the accumulated verification timer. This is an offline analysis of E13 with E14 as the service control, plus E05 and E11 for the project figures. No new hardware runs. From this ticket run `MPLCONFIGDIR=/tmp/gb10-mpl python3 scripts/27-report.py` with Matplotlib 3.9.2. See [script](../scripts/27-report.py) and [full precision calculation](../scripts/27-results.txt).

**Method.** Skip the one HTTP warm-up log. Join the next nine lines to sequential code, prose and math requests by order. Check the sum of the width histogram against rounds and its first moment minus rounds against drafted. Require identical counts and estimated sums for the three repeats of each case. Use the median of the three observed `v_ms` values. Use the CLI's own calibration for its one 128-token case. The estimate is the dot product of `w_hist` and `costs`. Excess is 100 × (observed / estimate − 1).

| Case | Rounds | Accepted / drafted | Plain tail | Estimate ms | Observed ms | Excess |
|---|---:|---:|---:|---:|---:|---:|
| Code | 61 | 98 / 249 | 0 | 2089.998851 | 2366.3 | 13.2202% |
| Prose | 63 | 95 / 210 | 1 | 2057.406743 | 2310.3 | 12.2918% |
| Math | 49 | 110 / 237 | 0 | 1774.970194 | 1873.6 | 5.5567% |
| CLI | 26 | 100 / 180 | 1 | 999.916638 | 1287.3 | 28.7407% |

**Interpretation.** The timer includes plain tails, the histogram does not. The code and math gaps persist without this asymmetry. Warm-up replays twice per synchronization, unlike normal round timing. The sums identify neither a specific width nor a cause. Even a uniformly wrong cost multiplier would leave the best width unchanged. Collect same-boundary individual timings before testing an updated policy.

**Second derivation.** The E11 trace processed 202 target rows for 127 transitions, yielding 71,104 routed pairs at 44 visits × 8 experts. It used 34,007 descriptors or 2.09086 pairs per descriptor. Plain generation of 127 transitions would require 44,704 descriptors by construction. The observed layout saved 23.9285% of those logical group evaluations. The additional opportunity for pairing was only 224 / 34,007 = 0.65869%. Neither fraction measures physical traffic. E11 has 175 drafted tokens and is separate from the 180-draft release CLI run.

## Rechecking the record

Run `python3 scripts/26-audit.py` from the ticket directory. It uses only saved data. The audit checks table entries, repetitions, digest relationships, descriptor totals and suite outcomes. It cannot recreate individual model activations or replace a fresh hardware measurement.

## Form for the next entry

- **ID, timestamp, hypothesis and decision being tested.** State what outcome would change the decision.
- **Provenance.** Record Git SHA and diff, script and exact invocation, device, driver, toolchain, hashes, load, other work and clock policy.
- **Control and intervention.** Record shape, data distribution, precision, cache state, order, repeat count and timing boundaries.
- **Observations.** Link dated raw evidence. Preserve all samples, units, precision, output comparisons and failure text.
- **Analysis.** Show the formula, spread and conflicting evidence. Distinguish estimates from measured counters.
- **Decision and next control.** State what remains unproven. Link any later correction here without deleting the earlier observation.
