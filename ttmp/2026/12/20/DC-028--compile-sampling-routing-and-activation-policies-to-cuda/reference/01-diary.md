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
