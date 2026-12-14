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
