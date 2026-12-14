---
Title: Investigation diary
Ticket: GB10-003
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Select the correct native CUDA image on Linux AArch64 and verify device loading, build coverage and full-model behavior."
LastUpdated: 2026-12-13T19:36:07.480949577-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Select the Spark image at build time and device startup

The release code used one target name for the build and a different one at runtime on GB10. I replaced the previous temporary mapping with a native architecture variant, a Cargo target default and smoke tests for all embedded tables. The device code has not changed.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Make the first milestone a clean Spark build. Archive the build and replay procedures with it.

**Inferred user intent** — Allow a new developer to run actual models without patching generated files or giving up desktop packages.

### What I did

- Created the ticket and read `build.rs`, `runtime.rs`, the cubin table generator, `kernels_smoke.rs` and the source build instructions.
- Probed Rust compilation with `bash scripts/00-rust-target.sh`. Used `rustc --print cfg` on the Spark. Added `Sm121a` with cc 121 and name `sm_121a`. Defaulted to one image on Linux AArch64 using Cargo's target. Left explicit lists, primary and extra overrides intact.
- Replaced the unconditional desktop assumptions in smoke tests. Moved the complete required entry-point list into a loop over embedded tables and kept a separate architecture matrix test.
- Started `01-native.sh` and `02-matrix.sh native` with tmux. Queued `03-control.sh` once both had ended, then `02-matrix.sh triple`. Checked the Spark had zero percent GPU utilization before starting.

### Why

The existing exact lookup already understands arbitrary table names. Using it keeps the desktop fallback and driver behavior in one place. An environment-only build recipe leaves capability 12.1 mapped to the non-accelerated name.

### What worked

The explicit compile-time option probe passed with local rustc 1.88.0 on x86_64 Linux. Spark rustc 1.100.0 printed aarch64 and linux. The clean build started with CUDA 13.0.88, and the test run reached the device fixtures.

### What didn't work

The initial probe used `rustc --emit=metadata -o /dev/null` and reported “failed to write /dev/null: Device or resource busy (os error 16)”. Emitting to stdout with redirection fixed it. `rustfmt --edition 2021 --check` reports pre-existing formatting changes starting in build.rs line 46. I kept unrelated formatting unchanged. Optional checks for cgroup cpu.max and memory.max returned “No such file or directory”.

### What I learned

Cargo builds for the target triple. Testing the build host alone would choose the wrong default for cross compilation. The architecture-specific suffix is significant even when the numeric capability is correct.

### What was tricky to build

A list can include the tested GPU in third position. Comparing only the primary CUBINS array would have missed the module table selected on the actual GPU. I used the existing CUBIN_TABLES iterator.

### What warrants a second pair of eyes

The change to the Linux AArch64 default applies to other AArch64 platforms as well. Explicit CUDA_ARCHS remains the path to a different deployment. Confirm the three-image build includes the same exported kernels on Ampere.

### What should be done in the future

Record the log digests, loaded architecture and exact full-model comparison. Keep packaging success separate from generation quality.

### Code review instructions

Read the four match additions in runtime.rs, the precedence in resolve_target_archs, and the first three CUDA tests in kernels_smoke.rs. Review README.md under Build from source.

### Technical details

The isolated checkout is /tmp/lunatic-gb10-dev.lxr1jNC4/repo on bling.local at 3b3fc97 plus the listed files. Shell scripts run in its parent directory. Logs are redirected with both streams. The first tmux session was gb3-native. Source checksums are printed before compilation.

## Step 2: Validate two packages and publish the native port

The native implementation is in commit `327d51a01f4ba1b2deeb266ba6dd36969f6b5712`. Both package layouts loaded on GB10. Two full-model runs reproduced the discrepancy from the original study. The complete tutorial is in go-go-parc as `984f1e68aa2ad631773902876d0897cf89e5bdc1`.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Finish this milestone with measurements, a reproducible procedure and a full Obsidian article.

**Inferred user intent** — Ensure the next engineer can distinguish packaging success from numerical correctness.

### What I did

- Collected 01-native.txt, 02-native.txt, 02-triple.txt and 03-control.txt from the Spark. Checked SHA-256, the generated primary key, the triple list order, the log of the live device test and the test counts.
- Ran `bash repo/ttmp/2026/12/13/GB10-003--native-cuda-module-selection-for-dgx-spark/scripts/03-control.sh` a second time on the same release binary after other GPU work finished, saving 03-repeat.txt. Compared both to GB10-001 E13–E16.
- Consulted NVIDIA's GPU list, the CUDA 13 compiler manual, the programming guide and the Cargo build script reference. Stored links and implications in the article and GB10-002's public source record.
- Copied the full article to `Projects/2026/12/13/PROJECT REPORT - GB10-003 - How lunatic-local selects a CUDA binary on DGX Spark.md`. Checked YAML, 2,424 body words, identical text, local links, the previous report link, Pandoc parsing and a Mermaid render of eight nodes with seven edges. Verified the vault's upstream before and after a one-file commit and push.

### Why

The architecture-only patch should release the previous binary restriction. A CLI comparison on the original workload provides an additional check that the unmodified kernel math still behaves the same.

### What worked

Native package 15+11+7+1 tests passed, three-image suite 15 passed. Native 128-token repetitions 49.24/48.97 plain and 102.22/103.07 DSpark. In both, three of five greedy comparisons were exact. Git ls-remote returned 984f1e68aa2ad631773902876d0897cf89e5bdc1 for go-go-parc main.

### What didn't work

The TLS and storage reference comparisons still disagreed after the port. A different development build and, late in the first parity check, device tests overlapped with the initial control. I repeated it without those GPU tests. CPU compilation continued, so these are installation controls. The server warning at lib.rs:1214 predates the port.

### What I learned

One GPU can check an entire package's compiled entry points and can execute only compatible images. The desktop binary checks are structural. The 5090 and 3090 have not been physically tested.

### What was tricky to build

The first binary-search call includes prefill, an initial prediction and usually a final plain step. The 26 rounds in the second run account for 126 of 128 tokens. I reported both denominators and separated the five-prompt validation.

### What warrants a second pair of eyes

Review the new Linux AArch64 default against the intended distribution machines. The override takes priority. In particular, this is a source build, not a prebuilt archive release.

### What should be done in the future

Use GB10-004 for output equality and GB10-005 for the Inco draft integration. Future desktop testing can validate the other devices on hardware.

### Code review instructions

Check the source in 327d51a. See sections 5–7 of the analysis for the command sequence and measured rows. Compare the two source and binary digests in 01-native.txt to those in the control files.

### Technical details

Control times in UTC were 00:53:37–00:55:09 and 00:56:37–00:57:59 on December 14. The new tasks use the local ticket date, December 13. Driver 580.178.04. Release binary perf_inkling SHA-256 4eeabff602da8440f3060a431c37b5466e1160dbc5d7c7028e3bb5bb79197537. No untracked vault research artifacts were included.
