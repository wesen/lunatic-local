---
Title: Diary
Ticket: DC-028
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and publication history for DC-028."
LastUpdated: 2026-12-20T18:54:00.062750443-05:00
WhatFor: "Trace the evidence and open work behind the guide."
WhenToUse: "Use before adding a generated policy at any of the three model sites."
---

# Diary

## Step 1. Check program order, eligibility and model edits

I read the programmed sampler, finite profile cursor, both MoE routing paths and the activation policy. I then enumerated a score-order counterexample before specifying any generated replacement. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Assistant interpretation** — Write and deliver the guide for DC-028 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `crates/inference-programs/src/application.rs` and `crates/inference-programs/src/activation.rs` with the other sources linked in the guide.
- Ran `python3 ttmp/2026/12/20/DC-028--compile-sampling-routing-and-activation-policies-to-cuda/scripts/01-order-and-cost.py`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

A shorter code path can change arithmetic. Start with the existing sampler, a fixed-input result and checked access to the same model site.

### What worked

Moving a bias before the map changed the lower-ID greedy winner in one of 16 exactly representable pairs. The width-four grammar mask alone uses 124,160 bytes at this vocabulary size. All four application tests and the activation permission test passed. The current compiler accepted Adjust and produced the four edits in the documented order.

### What didn't work

No execution failures in the final ticket experiment. Logical bytes in the script do not measure physical traffic. No NVRTC version of the full sampler was built.

### What I learned

A permission check for steering must include the vector, target layer and scale, even when a graph implementation is already resident.

### What was tricky to build

The dynamic profile cursor advances only after accepted delivery. The small-row router is inside fused preparation. Prefix invalidation and graph identity need distinct checks.

### What warrants a second pair of eyes

Review both routing branches, host precision, seed derivation and site permissions. Verify whether the common CUDA source compiles in both compiler environments.

### What should be done in the future

Specify policy stages, specialize the programmed sampler and project grammar masks on device. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-compiling-inference-policies-into-specialized-cuda-kernels.md). Inspect [the probe](../scripts/01-order-and-cost.py) and compare the saved output. An existing baseline check is `cargo test --offline --locked -p inference-programs --lib application::`.

### Technical details

Build on DC-026, measure with DC-025 and use DC-027 for diagnostics. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-028 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-028 CUDA inference policies.pdf -> /ai/2026/12/20/DC-028
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Specify policy stages, specialize the programmed sampler and project grammar masks on device.


## Step 3. Share one sampling implementation between nvcc and NVRTC

I first isolated the parts of the existing selection kernel that depend only on CUDA intrinsics. Keeping the same reduction and candidate order makes direct comparisons possible.

### Prompt Context

**User prompt (verbatim)**

> Implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After eac ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).
>
> Use subagent if appropriate

**Assistant interpretation** — Implement and measure DC-028, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I moved the bit keys, warp sum, CTA argmax, argument layout, reduction, candidate sorting and row selection into three fragments under `crates/cuda/cu`. I wrote a small library probe that compiles exactly these fragments plus native type declarations.

### Why

A second sampler would introduce independent choices about tie handling, nucleus mass, the shortlist and random bits. The static entry and generated wrapper can instantiate the same device function.

### What worked

`python3 scripts/03-nvrtc.py`, using the ticket script from the checkout root on bling, produced an sm_121 cubin of 78,472 bytes. Both the CLI and perf binary then built from the native include path in 49.32 seconds.

### What didn't work

The headerless toolchain cannot directly include the general model headers. Keeping BF16 and tensor operations out of these fragments avoided a new include path and extra dependencies.

### What I learned

The existing Cargo build already registers changes to each entry under `cu`. No separate rebuild list was needed.

### What was tricky to build

The CTA argmax is also called by other speculative paths earlier in the translation unit. I placed the include at the first original definition, before those call sites.

### What warrants a second pair of eyes

The initial probe verifies code generation only. A valid image does not establish numerical equivalence or authorize a grammar or edit.

### What should be done in the future

Add the checked policy and compile one fused wrapper. Compare exact edited scores, IDs and failure words before trying live requests.

### Code review instructions

Compare the shared header bodies to the previous `inkling2_mtp.cu`, `common.cuh` and `inkling2_common.cuh`. Review the two argument definitions for the same alignment.

### Technical details

The probe uses the production architecture and flags `-arch=sm_121 --std=c++17 --ftz=false`. Native binaries use `cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda --bin lunatic-local`.


## Step 4. Bind compiled policies to the sampled head and the target forward pass

The generated sampler is opt-in through `s.fuse()` at the beginning of a sampling handler. The existing sampling path remains available as a matched control. I implemented affine ranking and operation-specific activation kernels at the existing sites.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-028, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I extended both front ends and host verification. The compiler specializes field-independent edits by their exact bits, including repeated edits, and keeps conditional programs on the checked packed ABI. The immutable profile table and tentative row list feed a mask-rendering kernel. I also added `rank_scale` before expert ranking and template specializations for the three authorized activation behaviors.

### Why

Mandatory compilation would impose NVRTC startup and a different launch shape on all clients. Using one direct request-level choice permits measurement with the same logical policy. Rank expressions with coefficients fixed per expert and layer can be evaluated inside existing native kernels without recompiling their tensor operations.

### What worked

The 14 inference frontend tests and the TypeScript fixture suite passed. All eight registry tests, the four grammar tests and five graph-cache tests passed. The release test binary, perf harness and server built on the Spark.

### What didn't work

Piping a verbose Node run into `head` closed stdout early and Node reported `EPIPE`. A full run reported zero test failures. The earlier shape of the route table allowed only an additive bias.

### What I learned

The profile walker must decide which tentative rows are live before the interpreter evaluates a dynamic edit. A dead suffix could otherwise produce an invalid token ID. I kept the short ordered walk shared with the host oracle, moved distance filtering and vocabulary-wide word construction to CUDA, and excluded the transient table pointer from graph capture.

### What was tricky to build

The activation and router paths run inside existing model kernels. Ranking now reads a packed scale and bias only on Qwen4 softmax paths. The sigmoid code still uses its native scalar bias. The main sampler sees an FP32 scratch projection and row probes see the unedited projection.

### What warrants a second pair of eyes

Review the first-edit requirement for `fuse`, the packed-plan fallback for branches and the lifetime of the prepass table. In particular, the row mask and host-written header occupy disjoint addresses.

### What should be done in the future

Qualify graph and direct operation on GB10. Retain the default if the additional code generation does not reduce request time.

### Code review instructions

Read `SamplePolicy`, `mode_graphs.rs`, `logit_jit/sampler.rs`, `sample_rows.cuh`, `qwen4_runner/grammar.rs`, `q4_rank` and `activation_site`. Review the three softmax score sites and the two storage formats independently.

### Technical details

A gain in [0,1] attenuates a score without amplifying its magnitude. Multiplication rounds before the independent bias addition. Both dynamic and constant plans retain the existing sampling validation. Width capacity is the runner's `MAX_VERIFY_W`.


## Step 5. Define equal-input tests and the live schedule

With the release builds available, I prepared fixtures that distinguish application semantics from launch costs. The GPU is shared with the reproduction panel, so these checks are deliberately staged before measurement.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-028, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I added direct and replay comparisons against the native sampler, a test over every two-token suffix in a small finite language, guard-column tests for BF16 and FP32, and exact affine-versus-bias controls at 1, 64 and 65 rows. The live driver covers repeated order reversal, prefix changes, cancellation, mode retirement and both profile paths.

### Why

Text equality can conceal different weights, a stale pointer or a corrupted unused activation. Equal inputs and exact representations expose those errors directly.

### What worked

All eleven CPU tests in the CUDA crate, fifteen inference library tests and eight registry tests passed. The CLI regenerated `05-panel.json` byte for byte. The ignored hardware tests compiled on the Spark. The DC-028 doctor check passed.

### What didn't work

The initial test fixture borrowed a mutable temporary `usize::MAX` and emitted a compiler warning. I changed it to a local work counter before collecting results.

### What I learned

One-hot activations at the first coordinate and exact BF16 expert weights e/256 let the routing fixture force identical rank by two different legal operations. Equal original logits must give bit-identical selected weights.

### What was tricky to build

Kernel launch configuration and scratch sizes must match the small-row and large-row paths independently. The fused kernel includes quantization and the larger arm starts after the gate projection.

### What warrants a second pair of eyes

The router cost samples cover different work on each side of the threshold. Only comparisons within the same width have an interpretation.

### What should be done in the future

Run the hardware tests, activation study and two complete isolated live schedules after the GPU handoff.

### Code review instructions

Check the GPU oracle first in `policy_tests.rs`, the paired sampler test in `logit_jit/tests.rs` and the program fixture in `04-panel.inference`. Then inspect the coverage of the generated JSON against the registry.

### Technical details

The timing protocol follows the 31 measured replays of DC-024 with an untimed warmup. The request driver uses the DC-025 output length and two repetitions of both arm orders.


## Step 6. Verify the specialized policies and separate two incorrect test assumptions

I ran the ignored CUDA tests and matched live workloads in a private checkout on bling after the other timing series. The initial tests exposed two assumptions in the qualification harness. I preserved the diagnosis and corrected the controls before measuring again.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-028, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I compared staged and generated draws, mapped grammar words, router outputs and activation records. I then exercised graph and direct service execution on the coding prompt, two application profiles, a queued request whose revision was retired, and a separate composition schedule with DC-026 counters. The DC-016 study repeated activation changes in both orders.

### Why

The compiler needs an equal-input semantic comparison and a separate measurement of useful delivery. The prompt is DC-010's coding question with a 64-token limit, and the width-four selector is the same for each paired arm.

### What worked

All five CUDA cases passed after correction. The two sampled policies agreed on all 672 large-vocabulary seeded draws, the four-row fixture and every error word. All 147 grammar projections matched. Guard columns and summaries were exact. The activation study completed 16 diagnostic score comparisons and 64 generation calls. The graph and direct records agreed for all 64 main calls and seven composition calls per path.

### What didn't work

The first 64-row router comparison failed at `policy_tests.rs:312`. The four arrays disagreed in [0, 0, 432, 0] places for IDs, weights, scatter storage and offsets. Both scatter arrays were permutations of all 512 source pairs. The CUDA code reserves slots with `atomicAdd` so ordering inside one expert span is unspecified. I added a full bijection check and sorted only within each validated expert span. The first cache assertion also saw zero hits after an ordinary request with no draft. I added a speculative prime before testing the routing intervention. The activation socket test hit `Operation not permitted` in the sandbox and passed in the approved local retry.

### What I learned

The warmed graph comparison was slower with fusion. At temperature zero, pooled HTTP throughput moved from 136.093 to 133.279 tokens/s. At 0.7 it moved from 126.064 to 124.224. The fused block performs the entire map within one CTA per row. Replay time for a width-four head increased from 207.072 to 233.856 microseconds. Keep fusion explicit.

### What was tricky to build

The physical order inside a packed expert span is not the order of selected experts for one token. The former can change, but the latter, its weights, the source assignments and every span boundary must agree. A separate check verified that expert zero could win the ranking and still receive less weight than expert 254.

### What warrants a second pair of eyes

Review the measurement clocks. The grammar benchmark recorded 0.592 microseconds on the host and 4.832 in an ordered device interval for a sparse fixture. These clocks omit different costs. The first compiled request includes 253.664 milliseconds of compilation. All performance claims are local to this Spark.

### What should be done in the future

A future sampler experiment could split the vocabulary across blocks and retain a deterministic merge. It must account for the additional scratch and launch costs. I left the existing default intact.

### Code review instructions

Rebuild the panel with the command in `index.md`, run `07-compare.py` and compare it to `08-results.txt`. Review `retest.log`, `mask.log` and the preserved activation records before interpreting the HTTP timings. Both composition histograms and the separate 4,092-token prompt passed.

### Technical details

The request sequence credited [36, 0, 36, 0] prompt tokens for unedited, ranked, repeated ranked and restored execution. Staged and fused heads reported identical distributions over 77 greedy and 85 sampled rows. The 35 inference-program tests and 11 host-side CUDA tests passed. The local Python formatter shim was absent from the selected interpreter. I checked the installed formatter on a one-line input, then formatted and linted the three acquisition and analysis scripts.


## Step 7. Publish the policy analysis

I wrote the final project report around a two-token counterexample. Reversing the dense transform and a sparse edit changes the greedy choice even when every intermediate value has an exact binary32 representation. This gives the reader a concrete reason to inspect the order of writes and barriers in the CUDA sampler.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-028, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I followed the policy from the language front ends through binding and graph capture. I documented the grammar walk, expert ranking and activation tests, then checked the tables against `scripts/retest.log`, `scripts/mask.log` and `scripts/08-results.txt`. I included reproduction commands and links to the observer, application, benchmark and compiler reports.

### Why

The sampling work has three separate costs. The operator needs to know how much time the first compilation requires, how long the isolated kernel runs and what a client observes across repeated requests. Combining those measurements would obscure which changes affect a warm service.

### What worked

Validated the note metadata and all five Obsidian links. Committed only the new report in go-go-parc, pushed `main` and confirmed that `git ls-remote origin refs/heads/main` returned `2ae639b7cf5c152bca006af4aa61454640fd338d`.

### What didn't work

Removing one launch increased the measured median sampler time at every tested width. The largest difference was 213.888 µs at sixteen rows. I kept fusion opt-in and reported the negative result.

### What I learned

One block per row leaves 970 vocabulary entries per thread for the dense operation. The separate map can distribute the same vocabulary across blocks. The observations motivate a profiling experiment but do not isolate the cause of the slowdown.

### What was tricky to build

The first fused request included a 253.664 ms compile. The paired rate for replay, 136.093 to 133.279 tokens/s, uses only warm requests. I also separated the two histogram comparisons from the independent 4,092-token context boundary case.

### What warrants a second pair of eyes

Check the test’s equivalence relation for packed routing assignments. The order within an expert’s span can vary. Ordered IDs, softmax weights, offsets and membership of each span must still agree. The report explains the initial failure and the corrected assertion.

### What should be done in the future

Profile memory access and thread utilization before pursuing a multi-block sampler. A future comparison must count the merge of partial results and preserve the draw for each logical position.

### Code review instructions

Review the [published report](https://github.com/go-go-golems/go-go-parc/blob/2ae639b7cf5c152bca006af4aa61454640fd338d/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-028%20-%20Compiling%20sampling%20and%20model%20policies%20for%20Qwen4.md). Run `python3 scripts/07-compare.py | diff - scripts/08-results.txt` from the ticket directory, then compare the isolated timings with the GPU logs.

### Technical details

Source revision `8a3d122` includes the preserved traces and the decision. The vault note is `Projects/2026/12/20/PROJECT REPORT - DC-028 - Compiling sampling and model policies for Qwen4.md`. It was published separately from the implementation.
