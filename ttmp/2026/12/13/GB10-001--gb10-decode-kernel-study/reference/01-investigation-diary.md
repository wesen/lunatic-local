---
Title: Investigation diary
Ticket: GB10-001
Status: active
Topics:
    - cuda
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/build.rs
      Note: CUDA target selection
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Architecture name and lookup
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-13T18:26:48.352624753-05:00
WhatFor: ""
WhenToUse: ""
---
# GB10 investigation diary

## Step 1: Establish a runnable baseline

I started from the build and driver lookup because a fast kernel cannot help a binary that fails to select its modules. The GB10 accepted every translation unit with the architecture-specific target. A one-line change in a temporary clone was sufficient to start the native model.

### Prompt Context

**User prompt (verbatim)**

> Analyze this, and work out how to do a killer optimized kernel for the GB10 dgx spark at manuel@bling.local .
>
> Then report. you can use online resources and all kinds of stuff.

> you can use git history or so to figure out the philosophy and techniques used for the project itself

> the optimization philosophy, you can look at what people do today for the gb10 online, high quality resources and projects and all. compare the speeds and such.

> Yes, copy those files and run the tests

> you can clone the repo over there as well, since it's probably better adapted.

> keep a ll scripts and experiments in te scripts folder of the docmgr ticket, and commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

> Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.

**Assistant interpretation** — Research, prototype, measure and teach. Keep production changes reviewable in the ticket.

**Inferred user intent** — An engineer should be able to reproduce the result and decide which optimization is worth implementing.

### What I did

- Checked both revisions at 3b3fc97. Used an isolated SSH scratch directory and tmux sessions. Read the CUDA history, notably 1a09a7c, 3637920 and b59fe64.
- Pinned docmgr to the local root because the inherited configuration pointed to an unrelated repository.
- Generated the lookup header with the actual build script. Probed CUDA properties and driver module loading with scripts 01 through 03. Built the CLI and benchmark with script 00 in the remote clone.

### Why

The device query and cubin tag are separate decisions. Passing an NVCC flag alone cannot fix a missing table match. The repository already accepts an explicit target list.

### What worked

- CUDA 13.0.88 on AArch64, driver 580.178.04, 48 SMs, 24 MiB L2. All 14 native modules loaded. The optimized dev profile built with Rust 1.100.0 in 24.68 seconds.
- `git apply --check` accepted the captured patch locally. Native model execution confirmed lookup from Rust.

### What didn't work

- `ssh -o BatchMode=yes -o ConnectTimeout=7 manuel@bling.local` initially reported “Name or service not known”. Escalated access worked. Automatic review separately blocked source export. The user explicitly approved the transfer before I retried it.
- `bash 03-compile.sh` produced “Instruction 'cvt with .e2m1x2' not supported on .target 'sm_121'” and “sm_120a/moe.cubin CUDA_ERROR_NO_BINARY_FOR_GPU”. See the selected diagnostics in 03-results.txt.
- `CUDA_ARCHS=sm_121a ~/.cargo/bin/cargo build --locked --release --no-default-features --features cuda --bin perf_inkling --bin lunatic-local` spent several minutes in rustc optimization. The first premature invocation of `bash 04-run.sh baseline` printed “repo/target/release/lunatic-local: No such file or directory”. Used the optimized dev build for measurements. NVCC still uses -O3.
- `repo/target/debug/lunatic-local info /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --slots 1` returned “Error: No such device (os error 19)”. The info handler opens a GGUF file. Checked available system memory and proved this configuration with perf_inkling before serving.

### What I learned

The release archive and a native source build have different requirements. This test used the native checkpoint already present on the host. No GGUF conversion was involved.

### What was tricky to build

The noninteractive SSH shell could not find Cargo by name. The installed executable worked by its explicit path. Using the actual table generator avoided reproducing the Rust constant parser.

### What warrants a second pair of eyes

The local patch changes only the tag for Other(121). A production implementation should test the round trip through device lookup and graph execution.

### What should be done in the future

Keep an AArch64 build and driver-load smoke test when releasing a Spark binary.

### Code review instructions

Start with runtime.rs at Sm::arch_name and cubins_for_arch. Read resolve_target_archs in build.rs and compare 00-sm121a.patch against 03-results.txt.

### Technical details

The working build selects sm_121a explicitly. It retains the driver API loader and compiled ELF tables. Scratch data lived under /tmp/lunatic-gb10.owaSPL0F on bling.local. The ticket carries sources and selected results, excluding build products and checkpoints.
