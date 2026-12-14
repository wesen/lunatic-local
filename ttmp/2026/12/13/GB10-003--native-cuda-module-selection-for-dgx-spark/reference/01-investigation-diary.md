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
