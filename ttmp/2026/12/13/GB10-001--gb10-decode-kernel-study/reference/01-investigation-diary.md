---
Title: Investigation diary
Ticket: GB10-001
Status: active
Topics:
    - architecture
    - intern-guide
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

## Step 2: Find the expensive work and test the obvious changes

I measured whole requests before deciding whether to rewrite a kernel. The expert projections accounted for over half of the summed kernel duration during speculative rounds. The three-stage CUDA code was already close to a simple streaming read, so I tested whether I could remove staging overhead without sacrificing locality.

### Prompt Context

**User prompt** — See Step 1, particularly the requests for the project's philosophy, comparison and retained experiments.

**Assistant interpretation** — Measure the actual deployed path, isolate its arithmetic and show which improvements survive real workloads.

**Inferred user intent** — Avoid spending weeks optimizing a resource that has little headroom.

**Commit (code)** — a2ff22d, “research(gb10): prove native SM121a module loading and record the Spark port”.

### What I did

- Ran the dev-profile equivalent of `bash 04-run.sh baseline` then `bash 04-run.sh profile` in tmux. The archived script now uses the exact debug directory containing the optimized executables.
- Used Nsight Systems 2025.3.2 with graph node tracing. Queried SQLite with 11-profile.py. The output in 11-results.txt also contains the harness and stream records. Raw traces are regenerable and remain outside Git.
- Generated variants directly from W13/W2 using 05-variants.py. Swept three binary choices with the same weights and routing in 06-bench.cu. Each sample visits all 128 physical experts twice. Alternating forward and reverse sweeps give each variant three early and three late placements.
- Ran the synthetic test by itself after model checks. The first block in 07-results.txt is authoritative. Earlier exploratory sweeps follow, including one overlapping another workload.
- Ran 09-serve.sh against loopback. The client parses only the literal prompt data from a pinned public file. It hashes streamed text separately from the throughput calculation.

### Why

W13 and W2 use the same packed layout and are linked by the precision of the intermediate. Measuring both with the quantizer preserves the tradeoff. The tensor shapes, number of routed pairs and number of weight scans matter more than a peak FLOPS number.

### What worked

- Plain 47.39 tok/s and DSpark 96.01 tok/s on the binary search fixture. The separate nine-request median was 67.16 tok/s. All returned 160 tokens. Each case repeated its hash across three calls.
- The last 127 plain graphs each had 674 nodes. The last 27 pipeline graphs each had 742 nodes. Every selected graph had 44 NVFP4 W13 calls. W13 plus W2 cost 29.19 ms per pipeline graph summed across visits.
- All 32 variant/shape combinations passed a bit comparison of the final pair partials on bank zero. The baseline 170.45 microseconds for eight expert groups was faster than direct loads at 175.04. With 32 groups the smaller tile cut 648.67 to 641.68 microseconds.

### What didn't work

- Compiling the executable with `/usr/local/cuda/bin/nvcc -arch=sm_121a -O3 -std=c++17 -diag-suppress 177 06-bench.cu -o bench` also targeted generic compute_121 on this toolkit. ptxas reported “Instruction 'cvt with .e2m1x2' not supported on .target 'sm_121'”. Explicit `-gencode arch=compute_121a,code=sm_121a` worked.
- `bash 10-checks.sh` reproduced “5-prompt plain vs DSpark greedy summary: 3/5 exact”. Disabling PDL left the same two first differences. BF16 KV produced 1/5 exact. See 10-results.txt. This was present before the experimental dispatch.
- Git first reported “Unable to create '/home/manuel/code/others/llms/lunatic-local/.git/index.lock': Read-only file system”. The approved escalation allowed ticket commits.

### What I learned

Different widths change both the routing workload and the cost of the next draft. In the HTTP run math emitted 3.31 tokens per round while prose emitted 2.37. A stable repeated hash does not establish agreement with a plain decode.

### What was tricky to build

The profiler's default summary includes repacking and warm-up. Grouping by correlation ID and counting both NVFP4 and MTP nodes isolated the actual tail of the capture. The speculative trace ended with a plain step, excluded from the 27-graph subset. Individual node durations can overlap.

### What warrants a second pair of eyes

The synthetic test checks the final float buffer for one routing bank per shape. It cannot certify all intermediate values, real distributions or captured dependency behavior. The real-model parity mismatch needs a common-prefix replay.

### What should be done in the future

Run the smaller tile through the real runner. Compare against unchanged dispatch within one binary, then evaluate the correctness issue independently.

### Code review instructions

Compare the descriptor builder in inkling2_moe_sm120.cu around 3656 with 06-bench.cu. Review the timed boundaries in perf_inkling.rs around 390 and the SQL cohort in 11-profile.py. Use the checks in 10-results.txt even if the command exits successfully.

### Technical details

Results use decimal GB/s, CUDA event times for synthetic work and wall time for generation. The stream control reads 339,738,624 bytes. The reported VRAM field derives from total minus free in runner.rs and includes other users of shared memory.
