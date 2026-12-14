---
Title: Investigation diary
Ticket: GB10-005
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Add an explicit Inco DFlash2 drafter to native Inkling inference. Measure target agreement and effective progress against DSpark."
LastUpdated: 2026-12-13T19:54:48.146504046-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Identify the native draft checkpoint and its numerical contract

GB10-004 now has a target that agrees across the tested verification widths and context boundaries. Before connecting a new drafter I resolved how the Inkling release uses DFlash2. Its target supplies embeddings, intermediate states and a final classifier. The drafter has different attention geometry and an extra decision rule.

I saved revision-specific evidence for both the common implementation and the Inkling additions. This gives a reviewer enough information to reconstruct the contract without trusting an inference system that has already been modified.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions. Additional user prompt (verbatim) follows.

> feel free to search (and save) resources online for information, in case that helps

**Assistant interpretation** — Implement and measure a second native Inkling proposer. Use pinned source evidence, reuse the current backend and preserve an exact greedy target.

**Inferred user intent** — Reach the best single-user rate this system can provide on the actual Spark, without weakening the output checks.

### What I did

- Confirmed that the model and scripts at the pinned Inco revision exist. Read the safetensors header, offsets and dtypes on bling. Checked 81 tensors and the published SHA-256.
- Downloaded inert text copies of the DFlash source, Inco patch, config, card and public benchmark client. Recorded hashes and URLs in D01.
- Located the Qwen4 implementation and the Inkling tap, verify and accept functions. Compared the recurrence, rotary parameters and vocabulary.

### Why

Loading compatible tensor names cannot establish equivalent inference. Wrong attention visibility, wrong weight layout or an early vocabulary cap changes acceptance even if target verification is correct.

### What worked

Four visits and a block of eight agree with the existing capture layout. The classifier and embeddings are already resident. The existing two-tap convolution and selector can be adapted in the shared CUDA code.

### What didn't work

Initially the shared runner appeared to fit without changes. It assumed eight query heads per KV head and looked for theta in a different configuration field. Those assumptions fail for this model. The reference's generic selection logic also omits the Inco post-correction cap.

### What I learned

The pinned visibility mask is bidirectional within the noisy block. A previous-token correction on the ordered selection pass is independent of attention causality.

### What was tricky to build

The supplied Inco compatibility source edits another project by textual substitution. I read its replacement fragments as evidence and matched them to pinned upstream functions. I did not run those edits.

### What warrants a second pair of eyes

Check the correspondence between the final normalized tap, visit 48, and the code that captures recurrent visits. Review the effective, unpadded vocabulary bound separately from matrix allocation sizes.

### What should be done in the future

Add config and ABI tests. Measure proposals with and without an approximate shortlist only after verifying target IDs and state across committed prefixes.

### Code review instructions

Open reference/02 D01. Recreate the source snapshots with scripts/01-resources.sh and scripts/02-upstream.sh. Check the deployment revision in scripts/00-weights.sh before reading its output. Inspect the map of source line numbers in scripts/02-upstream.txt.

### Technical details

Model 4f9088ea66c21f2b99ed657d1941c306b03e84d2. z-lab source 1a3834c3bcadca24a3b996ef102ec8dd957514a0. DFlash2 dimensions are H=2304, 32/8 heads, D=128, intermediate 6912, window 2048, correction rank 256 and top k=16. The entire BF16 draft is 989975616 bytes on disk.
