---
Title: Investigation diary
Ticket: GB10-052
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Test numerical stability and causal effects of the release update on two mixture-of-experts models."
LastUpdated: 2026-12-14T16:17:18.68971541-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Find unstable greedy completions and identify a missing wait

The release comparison exposed a difference even when I reused the same binary. I separated that result from the earlier formatting issue and designed a test that needs no model sampling.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Audit which changes from the rebase affect the measured GB10 paths.

**Inferred user intent** — Explain unstable output with a test that can still be run after changing models.

### What I did

I grouped the original streams by request and binary, checked repeated response digests, inspected six scalar consumers and compared their producer before and after `8fb9bc8`. I staged a launch-only experiment, a delayed synthetic producer and the real producer in a captured graph.

### Why

A change to the sum order can alter a greedy token near a tie. That does not explain multiple answers in the same run from the same deterministic prompt. The next intervention must be narrower than a release rollback.

### What worked

The script reproduced every response-key count. NVCC 13.0.88 accepted separate probes of extended launch configuration and graph capture. Source inspection revealed a consumer that reads before it waits.

### What didn't work

The preexisting parity suite passed because it tested the dot product with already resident inputs. The first draft of my real-producer fixture used a context method absent from this runtime. DeviceBuffer::zero already synchronizes its writes. I removed the extra call and verified the overlay checksum before the queued build.

### What I learned

PDL can affect an older consumer when only its producer changes. Without an explicit trigger a producer implicitly allows the next kernel to begin on completion.

### What was tricky to build

I needed a control whose correct value is independent of approximation and summation order. Ones and zeros make an exact integer oracle for all three scalar formats.

### What warrants a second pair of eyes

Review `qsc_gemv_f16_m4` alongside the three one-row implementations. Confirm the CUDA graph uses the launch attribute on the consumer. Inspect the non-PDL results before attributing HTTP drift to launch order.

### What should be done in the future

Compare release output both ways, check all synthetic rows and rerun the rest of the QSC suite. Retest the precision experiment only after confirming deterministic greedy decoding.

### Code review instructions

Run 00-repeat.py and follow D01 through D03. Read runtime::Kernels::launch and the PDL helpers in common.cuh before the scalar launch call in qsc_cuda.rs. The research source is isolated from the Qwen3 prompt change.

### Technical details

Qwen3.6 changed visible characters at indices 203, 417 and 396. Flint had three of eleven repeated responses equal. The expected dot product for each of the six consumer implementations is exactly 2048.
