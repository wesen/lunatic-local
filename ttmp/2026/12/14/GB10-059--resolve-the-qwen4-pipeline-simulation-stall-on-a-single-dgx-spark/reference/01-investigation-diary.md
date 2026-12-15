---
Title: Investigation diary
Ticket: GB10-059
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Explain why a simulated four-stage Qwen4 test stopped after a successful forward pass during clean release qualification."
LastUpdated: 2026-12-14T18:54:50.358819681-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Locate the sampled prefill stall in the PLE transfer

A v0.4.8 integration test stalled after an apparently successful evaluation. On a repeat with GDB I found three pipeline workers waiting for their streams and the last rank blocked inside a row-index copy before it queued the scatter.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?
>
> how much until we're good enough?

**Assistant interpretation** — Compare the incoming pipeline code with the integrated source and diagnose the specific stalled test under a deadline.

**Inferred user intent** — Avoid mistaking correct first logits for working end-to-end execution on the Spark.

### What I did

I checked the failing test and worker functions across the two revisions. I marked every phase and worker command, ran with and without graphs and then collected a backtrace of the uninstrumented program under GDB.

### Why

A pipeline can make partial progress despite an ordering problem. Phase names identify the affected action, and stacks can show where the last producer stopped.

### What worked

Both runs reproduced a timeout. Disabling graph capture retained the prefill symptom. The untouched program stopped inside the ordinary blocking copy before that rank had submitted its gathers.

### What didn't work

The instrumented graph run progressed beyond the four-stage simulation. Treating the last log line as the failing kernel would have led to a different conclusion.

### What I learned

Several phases invoke the same PLE prefill helper. The diagnostic stack came from a sampled call even though the eager trace last showed plain generation.

### What was tricky to build

The shared-device simulation uses nonblocking CUDA streams. The observed host wait is evidence of a specific stalled transfer. It does not prove an undocumented scheduling rule.

### What warrants a second pair of eyes

Review buffer lifetime in the transfer-only control. The intended steady implementation stages indices in existing pinned scratch, waits before reuse and consumes them on the embedding stream.

### What should be done in the future

Measure both controls under identical assertions. Check all enabled tests and retain the topology limitations in the report.

### Code review instructions

Read `00-compare.txt`, `00-phase.txt.gz` and `01-stack.txt`. Follow the lead through `DeviceBuffer::write` to the next gather and the pending rank readiness check in `tp_comm.cu`.

### Technical details

Initial timeouts were bounded at 45 seconds. Follow-up calls receive 90 seconds per isolated test. P01–P04 preserve context, source hashes, commands and the reasons for these limits.

## Step 2: Reject both local transfer fixes and inspect the device-side dependencies

I tested a stream-ordered upload and a persistent scratch allocation. Both still timed out. I removed the experimental production diff and saved it with the exact transcript.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?
>
> how much until we're good enough?

**Assistant interpretation** — Treat the blocked copy as a testable explanation and preserve the negative evidence.

**Inferred user intent** — Avoid merging an attractive code change that fails to fix the behavior.

### What I did

I ran both candidates with graphs on and off, then tried the complete integration target. I added isolated controls for work queues and progress counters. I checked the CUDA driver documentation on stream and connection semantics.

### Why

Several simulated ranks can share a primary context. Stream operations can stall for reasons that do not appear as an explicit dependency in host source.

### What worked

The preallocated runner used the same row staging infrastructure, passed compilation and reproduced the problem even without the original blocking copy. This refutes a narrow explanation.

### What didn't work

All four isolated calls and the full target timed out. My first field-matching pattern also included a field name suffix and failed a check. I tightened the source match and parsed the result.

### What I learned

A backtrace identifies an observed waiting point. It cannot identify the first missing event in an asynchronous pipeline by itself.

### What was tricky to build

Reading the progress flags during a stall requires their backing allocations to remain live. The temporary probe keeps shared ownership and samples only the coherent counter arrays.

### What warrants a second pair of eyes

Check the number of streams and the two rings independently. Check that the mapping from rank to flag is the one used by the GPU kernels.

### What should be done in the future

Compare the queue experiments to the flag observations and retain the smallest effective correction. Re-run the original assertions without instrumentation.

### Code review instructions

Start with P05. Confirm `git diff -- crates/cuda/src/qwen4.rs` no longer contains the candidate. Read `05-watch.py` alongside `pp_ple_pull_bf16` and `pp_dma_wait_ready`.

### Technical details

All four isolated retries were bounded at 90 seconds. The full test was bounded at 180 seconds. `03-scratch.patch.gz` remains a reproducible negative result.
