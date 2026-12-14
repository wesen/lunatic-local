---
Title: Experiment log and numerical results
Ticket: GB10-042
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
LastUpdated: 2026-12-14T12:55:21.58577108-05:00
WhatFor: ""
WhenToUse: ""
---

## R01 · 2026-12-14 17:54–17:55 UTC · Select a recurring source of elapsed time

The [complete mixed run](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/11-budget.txt) spends 3,034.720195 seconds on AIME 2026 #15 and 2,046.713627 on #30. Test the former first. All five #15 samples ran to the 65,536-token limit. The #30 lengths ranged from 32,357 to 65,536. The full input, fixture selector, cap, temperature, proposal and presence settings stay at their public values. The first source seed is 7632647173703958409. This is request 38 (zero based) in the mixed schedule, 305 prompt tokens, 65,536 outputs and 107.4856 completion tokens/s including prefill and token zero in that service run.

Here we use a fresh direct process, one warmup and no earlier requests. The public service used a different release build, an HTTP layer and the evolving proposal vocabulary. Use direct tests to compare where verification time goes. The rate of a complete service workload still comes from GB10-022. Do not infer an overall speedup by comparing a development run to the release HTTP request.

## R02 · 17:54–18:08 UTC · Define the GPU capture window and the two timers

The Spark's `nsys profile --help` lists `cudaProfilerApi` and `--capture-range-end=stop`. Its CUDA 13.0.88 installation declares `cuProfilerStart` and `cuProfilerStop` in `cudaProfiler.h` and the installed cudarc driver bindings expose `pub unsafe fn cuProfilerStart() -> CUresult`. At 18:01 UTC I queued [00-gate.sh](../scripts/00-gate.sh) and [00-gate.cu](../scripts/00-gate.cu) in tmux `gb42-gate`. The smallest GPU experiment launches one thread before, within and after a driver capture. The shell requires the middle name and rejects either outside name in the kernel summary. Only a successful probe enables the profiled replay.

[01-instrument.py](../scripts/01-instrument.py) modifies the existing production loop only in an isolated copy. It stores an integer timestamp after each synchronized round and its CPU commit, plus the input position, width, output count, new position, attention mode and periodic-prediction flag. It reserves one entry per potential output, a sufficient bound even when each round yields only one token. Allocation occurs before the verify timer. The final table prints after that timer. The enclosing diagnostic wall timer includes printing. Therefore use the existing `verify_secs` as the main interval in this test. The first row includes first-time graph work and the last row can include surplus accepted candidates. No outlier is excluded.

The profiled copy starts collecting at the first round beginning at or beyond 65,536 − 2,048 delivered tokens. The window is one full draft attention history and matches the sparse-attention token budget. Partial alignment leaves at most a block minus one token less than requested. Total trace size consequently scales with a single window rather than the entire 65,536-token answer. The alternative of feeding a generated suffix back as prompt would change the state of history-dependent prediction, presence penalties and sampling. Repeating the entire run costs more time and keeps those inputs in their original roles.

## R03 · 18:08–18:09 UTC · Schedule paired measurements and probe accounting

The clean tree `timeline42` came from GB10-002's `01-tree.sh` at `3b3fc97` with the 42 files changed in `crates` through `fe0ebf4`. Reuse GB10-024's injection harness, GB10-033's prompt selector and direct client, GB10-022's pinned inputs, and GB10-028's graph exporter. Their SHA-256 values are printed at launch. The generated runner (133,782 characters) passed a rustfmt 1.90 parser check, and `bash -n` accepted the [launcher](../scripts/01-run.sh). A new build of this Rust harness uses the established optimized development profile. The copy of the uninstrumented runner is restored at exit. From the Spark directory containing these trees use the following commands in separate sequential tmux jobs, returning the named files to this ticket.

```sh
d=ttmp/2026/12/14/GB10-042--profile-long-qwen4-reasoning-on-dgx-spark/scripts
bash timeline42/"$d"/00-gate.sh >gb42-gate.log 2>&1
echo $? >gb42-gate.rc
bash timeline42/"$d"/01-run.sh timeline42 build base >gb42-base.log 2>&1
bash timeline42/"$d"/01-run.sh timeline42 profile late base >gb42-late.log 2>&1
```

The first and second full runs were queued as `gb42-base` and `gb42-late` after `gb17-policy`. Use `python3 02-timeline.py 01-base.txt.gz 01-late.txt.gz` in the local scripts directory after compressing the streams via `gzip -n`. The [reducer](../scripts/02-timeline.py) requires exact identity of inputs, outputs and stop tokens. An accepted count excludes the additional decision, so the sum of produced positions is accepted plus rounds. The sum of delivered decode intervals excludes the prefill token, an EOS when present and any unused graph suffix. These values can differ legitimately.

The [probe](../scripts/02-probe.py) creates an irregular two-row dense-end round and an eight-row sparse round in 50 ms. It recorded 5/8 accepted proposals and five delivered intervals at 100/s. Including a stop in the six sink calls preserves those internal counters but yields four visible intervals at 80/s. All five deliberate counter or position mutations were rejected. See [02-probe.txt](../scripts/02-probe.txt).

## R04 · 22:06:04–22:06:08 UTC · Check the CUDA profiler interval

The [profiler probe](../scripts/00-gate.txt.gz) reached exactly the intended launch. Nsight Systems reported one `inside_capture()` instance, 1,248 ns. Neither outside kernel appeared. This verifies the capture boundary and CSV conversion for the installed toolchain. It gives no cost estimate for a Qwen4 operation. The base run started at 22:09:23 UTC after the Flint matrix.

## R05 · 22:09:23–22:22:27 UTC · Trace one complete AIME response

Use [the raw trace](../scripts/01-base.txt.gz) and run `python3 02-timeline.py 01-base.txt.gz >01-base-summary.txt` under this ticket's scripts directory. The first clock is the build and process start. The development build finished in 22.65 seconds. It ran at 131,072 context capacity, 4,096 prefill chunk, seed index 0 and the R01 settings. The pre-instrumentation runner SHA-256 is `056ea5b67228ccb409433df862251a49bf2f802116768512ce7ae635add316eb`. The runner and DFlash2 source blobs match archived `5bcd081`. The test uses the earlier vocabulary and model implementation. It precedes the HC and QSA changes. The reference [reduction](../scripts/01-base-summary.txt) includes positions, rates, widths, prompt and output digests.

There were 305 prompt tokens and 65,536 output tokens. No stop was observed. Prefill took 1.257974652 s. The synchronized loop took 706.534515494 s, including 48 ns beyond the last recorded timestamp. The external driver including output instrumentation took 707.804310197 s. The loop processed 65,535 visible intervals at 92.755553427/s, 21,665 rounds, 122,587 proposals and 43,874 accepted. Four extra positions were produced after accounting for the length cap. The mean was 3.024925 delivered intervals per round and 32.611794 ms per round. These numbers are a direct development diagnostic, separate from HTTP release rates.

| Width | Rounds | Delivered | Accepted | Drafted | Mean ms per round | Delivered/s |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 14,256 | 35,482 | 21,226 | 42,768 | 29.068148 | 85.623513 |
| 8 | 3,848 | 13,522 | 9,674 | 26,936 | 35.845533 | 98.032668 |
| 12 | 122 | 638 | 516 | 1,342 | 39.511309 | 132.354718 |
| 16 | 3,435 | 15,887 | 12,456 | 51,525 | 43.439373 | 106.471066 |

The remaining four rounds used 9, 7, 3 or 1 rows at the dense boundary. Accepted progress can be smaller than the width there. Of all width-16 rounds, 218 used the periodic proposal. At positions 32,768–34,815, the mean was 3.090498 intervals per 31.431843 ms, or 98.323785/s. At 63,488–65,535 the mean was 3.747253 per 34.100021 ms, or 109.890041/s. The table conditions on each decision the runner actually made. Choosing 16 everywhere cannot be justified by these group rates because successful histories influence the decision.

## R06 · 22:22–22:25 UTC · Intervene on the indexer alone

A full rebased release would also change the vocabulary, kernels and prompt path. To isolate the two indexer operations with identical computation elsewhere, generate `git diff 9bc8650^ 9bc8650 -- crates/cuda/src/qwen4_runner.rs crates/cuda/cu/qwen4_qsa.cu | gzip -n >03-select.patch.gz`. The [patch](../scripts/03-select.patch.gz) has SHA-256 `0d071cf62772deaec885d5a784d065ef05ba8f7d395aad7a1b30dc243c11b939`. On the earlier tree `git apply --check`, both hashes, the instrumentation and Rust parsing succeeded [locally](../scripts/03-local.txt). Git 2.43 also accepted `git apply --check --no-index --reverse` on the patched sources.

The [runner](../scripts/03-paired.sh) checks the original file pair and binary, builds a temporary intervention, and restores both sources on exit. The warm process order A1, B1, B2, A2 uses one fresh process per example after a repeated smoke input. Queue after `gb34-short`, followed by a separate profiled run on B. Issue the following from the Spark parent. The raw run logs use the corresponding `gb42-$arm.log` names.

```bash
d=timeline42/ttmp/2026/12/14/GB10-042--profile-long-qwen4-reasoning-on-dgx-spark/scripts
for arm in a1 b1 b2 a2 profile
do
    bash "$d/03-paired.sh" timeline42 "$arm"
done
```

GB10-028 `03-account.py` previously interpreted the caller's arguments at import time. A main guard now permits a second CLI to reuse its exact overlap rules. Running it on `ring.json.gz` still matched `04-ring.txt` byte for byte. The new [04-profile.py](../scripts/04-profile.py) charged all 566 historical graphs exactly in [its self-check](../scripts/04-check.txt). The [paired reducer](../scripts/04-compare.py) on four copies of R05 recovered the entire schedule and reported [zero differences](../scripts/04-zero.txt) in every stratum. Both require real event or schedule alignment before interpretation.

## R07 · 22:22:28–22:33:23 UTC · Attribute late work and expose run-order sensitivity

Retrieve [late capture](../scripts/late.json.gz), [the compressed Nsight summary](../scripts/runs/late/summary.csv.gz) and [the full second timeline](../scripts/01-late.txt.gz). Use `python3 02-timeline.py 01-base.txt.gz 01-late.txt.gz >02-summary.txt` and `python3 04-profile.py late.json.gz 01-late.txt.gz >04-late.txt`. The [timelines](../scripts/02-summary.txt) verify every prompt ID, all 65,536 output IDs, the same stop condition and exactly the same 21,665 decisions about width, context, periodicity, consumption and post-commit position. Instrumentation and repeated execution still changed elapsed time. The second prefill took 0.165370088 s and verification took 633.833499737 s at 103.394661259 intervals/s. The earlier run took 706.534515494 s. These are repeats of one binary. Treat the difference as a reason to run both orders.

The last window delivered 2,048 intervals across 542 graph replays. It accepted 1,510 of 4,326 proposals. The widths were 4 (203), 8 (167), 12 (8) and 16 (164). [All charges](../scripts/04-late.txt) account for 503,518 kernel records. Their graph spans sum to 17,773.283744 ms, with 94.397312 ms between graphs. The host window also includes acquisition overhead. Assign each overlapping interval once in launch order. End-to-end speed measurements use unprofiled repeats.

| Group | Mean ms per graph |
|---|---:|
| Expert gate and up, then down | 7.295820 + 3.519091 |
| Router and associated kernels | 1.367935 |
| Other trunk matrix operations | 7.416725 |
| Hyper-connections | 3.398812 |
| Gated recurrence | 1.126308 |
| QSA entire path | 2.709299 |
| Of which score and selection | 1.504931 + 0.450060 |
| Vocabulary projection and sampling | 2.258169 + 0.144075 |
| Commit | 0.858284 |
| Draft attention and other draft work | 0.412314 + 1.779160 |
| Remaining operations and gaps | 0.129243 + 0.376803 |
| Whole graph | 32.792036 |

The indexer consumes 5.961786% of this profile. It rises from 1.132124 ms at width 4 to 3.108680 ms at 16. The R06 intervention targets this subset. Removing the cost entirely would give about 6.34% more throughput in this particular window if everything else remained fixed. A larger claim needs independent evidence about other activity. The profiled graph measure excludes service, prefill and inter-graph delays.
