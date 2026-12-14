---
Title: Experiment log and numerical results
Ticket: GB10-055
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
LastUpdated: 2026-12-14T17:45:34.277353347-05:00
WhatFor: ""
WhenToUse: ""
---

## S01 · 2026-12-14 22:43:57–22:45:56 UTC · Separate the HTTP assertion from shutdown

Use the v0.4.8 integration with tests from `a8ee69c` and the Linux x86_64 development machine. Restore the standalone compiler under GB10-054's scripts directory with `bash ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/02-default.sh model`. The pinned CI compiler packages remain outside Git. The test target is `cargo +1.90.0 test --locked -p serve --test pure -- --test-threads=1 --nocapture` with the Vulkan feature. GB10-054's initial [stack run](../../GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/02-stack.txt.gz) built the default targets and then exited with signal 11 in the live issue 27 test. The completed request logged 85.49 ms. This is an application lifetime fault after service, separate from any claim about CUDA throughput.

The debugger was GNU GDB 15.0.50. With automatic loading and network symbol lookup disabled, the frame argument probe reported `none`. Run [00-stack.sh](../scripts/00-stack.sh) after building on the same revision. The binary name is Cargo's local default-feature hash. On a different build take its path from the `Running tests/pure.rs` line. [The stack](../scripts/00-stack.txt) shows a completed follow-up in 87.69 ms, then a Tokio worker dropping `serve::Backend`, `ModelGraph`, `Qwen4Gpu` and `RecordedCmd`. The fault is in `ash::device::Device::free_command_buffers`, called from `crates/vk/src/pipe.rs:28`. A successful debugger invocation by itself does not mean the child process exited normally.

## S02 · 22:46 UTC · Confirm the compiler rule and test the upstream release

Run from the repository root after assigning `d=ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts`. The Rust 1.90.0 [probe](../scripts/00-order.rs) constructs named fields in the reverse of declaration order. The [observed order](../scripts/00-order.txt) was graph, vision, GPU, sidecar, model.

```bash
mkdir -p "$d/.external"
rustc +1.90.0 --crate-name probe_field_order --edition 2021 "$d/00-order.rs" -o "$d/.external/order"
"$d/.external/order"
bash "$d/01-test.sh" upstream
```

The [unchanged archive](../scripts/01-upstream.txt) was `9ce565ee775e8e487afc2bd94ff631d555b9a2e9`. Build time was 59.85 s. After the client disconnected during a streamed response, its next three-token request finished in 90.48 ms. The Rust test binary failed on signal 11 and Cargo returned 101. This reproduces the issue independently of our HTTP changes.

The Rust [destructor definition](https://doc.rust-lang.org/reference/destructors.html#r-destructors.operation) specifies field declaration order for active variants. Vulkan specifies the effect of [destroying the command pool](https://docs.vulkan.org/refpages/latest/refpages/source/vkDestroyCommandPool.html) and the requirement to release children before [device destruction](https://docs.vulkan.org/refpages/latest/refpages/source/vkDestroyDevice.html). These reference pages were consulted at 22:46 UTC.

## S03 · 22:46:39–22:47:56 UTC · Verify the repair at three levels

Change only the order of the named fields of `Backend::Vulkan` and align the initializer in `crates/serve/src/lib.rs`, commit `43ed07d`. Code hash `b44ea757ded19d60a4a726e865f96f7ed4e0dddcb018a9deb37b524811fcf986` is recorded in the test logs. The patch was uncommitted when the two integrated tests ran on `a8ee69c`. Run the following from the project root.

```bash
bash "$d/01-test.sh" fixed
bash "$d/01-test.sh" suite
bash "$d/02-both.sh"
```

| Invocation | Reported follow-up in ms | Outcome |
|---|---:|---|
| Original integration | 85.49 | Signal 11 |
| Original integration under debugger | 87.69 | Signal 11 |
| Unmodified upstream | 90.48 | Signal 11 |
| [Fixed focused case](../scripts/01-fixed.txt) | 156.25 | 1 passed, 21 filtered |
| [Fixed server suite](../scripts/01-suite.txt) | 214.71 | 22 passed, 0 ignored, 0 failed |
| [Paired order trace](../scripts/02-trace.txt), upstream | 72.44 | Device first, signal 11 on the first record |
| Paired trace, fixed | 88.11 | Two command records first, then device, normal exit |

The upstream test includes its own one-second timeout and three-token response checks. Times are preserved to show which phase completed. These separate runs have different build and debugger activity. No performance ratio is warranted. The [breakpoint commands](../scripts/02-order.gdb) stop at the two source locations, count calls and immediately continue. The first `DROP_DEVICE records=0` on both runs belongs to the temporary availability probe. Compare only the events after `Issue #27 follow-up`. In particular, the fixed focused test did execute the Vulkan server and could not have passed merely by skipping an unavailable device.
