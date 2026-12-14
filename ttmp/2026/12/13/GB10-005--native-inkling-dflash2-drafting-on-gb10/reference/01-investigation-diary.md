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

## Step 2: Teach the shared block drafter the Inkling geometry

I modified the existing Qwen4 DFlash2 path. The new capability belongs in that implementation because the projections, convolution and selector already serve both models. An Inkling-only packing operation is needed because the target stores its captured features in separate planes.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Implement and measure a second native Inkling proposer. Use pinned source evidence, reuse the current backend and preserve an exact greedy target.

**Inferred user intent** — Reach the best single-user rate this system can provide on the actual Spark, without weakening the output checks.

### What I did

- Added an Inco fixture to the existing configuration tests. Read the nested rotary base and checked shapes before allocating fixed-width kernels.
- Extended the paired CUDA/Rust argument structs and the launch logic. Kept the causal noise limit for Qwen4. Kept valid IDs separate from the physical row stride.
- Added a vectorized tap packing kernel with the existing mix argument type. Ran the shared build and both config tests on the Spark.

### Why

A hardcoded eight-warp launch could address query heads beyond the Inkling allocation. An incorrect vocabulary stride would move every score row after the first.

### What worked

Both configuration tests passed and both binaries built. The two static ABI sizes agree across languages. The pinned upstream sources and D01 inputs are in 5d30d2e.

### What didn't work

Configuration-only testing cannot validate the numerical output of this network. The integration point in the live target still needs work.

### What I learned

The proposed checkpoint has 201024 physical vocabulary rows and 200058 usable IDs. The aligned GEMM can stay unchanged if top-k iterates only over real columns and retains the physical pitch.

### What was tricky to build

Variable-length commits follow the device-side position advance. Fixed-count commits in a captured graph use the starting position. The kernel must distinguish those cases. A chunk longer than the window can also create conflicting ring writes.

### What warrants a second pair of eyes

Inspect the updated C++ structs next to params.rs including the explicit padding. Check the scratch offsets separating partial and final top-k results.

### What should be done in the future

Connect the model runner, check actual hidden captures and exercise production calls on the Spark. Measure before optimizing the selector.

### Code review instructions

Review qwen4_config.rs, qwen4_dflash2.rs, cu/qwen4_dflash2.cu, then the smaller tap packing kernel in cu/inkling2_mtp.cu. Reproduce with scripts/03-shared.sh.

### Technical details

Test start and end, exact hashes and the one existing warning are saved in scripts/03-shared.txt. This is an intermediate, compiling change. The target does not select it until the following integration.

## Step 3: Connect the native target and diagnose a low-acceptance draft

An exact verifier can conceal an ineffective draft. I saved the first failing implementation and corrected the learned embedding input. I then checked the correctness of the context committed after the last ordinary step.

**Earlier commit** — 8648477 provided the shared model geometry.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Build and verify explicit native DFlash2 inference and keep the failure evidence.

**Inferred user intent** — Advance useful end-to-end generation with independently checkable exactness.

### What I did

- Connected one Inkling target to either the built-in DSpark or the explicit Inco path. Both use the existing target verification and graph machinery.
- Recorded a 45-token probe before and after applying the learned embedding norm. Replayed the selection with NumPy and retained candidate arrays.
- Repeated the state boundary matrix and corrected the last-step tap commit. Tested both entry points, negative controls and two sanitizer tools.

### Why

The new model has its own KV rings. A target-only state snapshot cannot restore them. The single-slot implementation disables snapshot reuse while DFlash2 is selected.

### What worked

108/139 coding proposals were accepted after fixing the input, versus 0/51 before. Both variants matched all 399 target IDs. All 24 state checks, 50 selected tests and the filtered memory and synchronization checks passed after the correction.

### What didn't work

The generic embedding lookup alone gave 35.18 tokens/s. The first state test stopped at draft position 68 with the target at 69. A command pointed at the wrong scratch tree once. The raw error, initial patch and pre-tail patch are retained.

### What I learned

The anchor and every mask row need the target's learned embedding norm. First-candidate correctness alone was misleading. Even the healthy draft missed the first guess on this TLS input.

### What was tricky to build

The target advances its position before committing the accepted rows in a pipelined graph. The update must derive the start from that end and the emitted count. An ordinary prefill chunk has a known start. A fixed-count commit uses its saved device start.

### What warrants a second pair of eyes

Check the four-slice offsets, end-versus-start handling, draft context validity on reset and the deliberately disabled prefix snapshots. Review callers of the changed open_on_device_with_slots signature and the optional embedding norm on both model families.

### What should be done in the future

Compare release HTTP launches and tg128. Use node timings to price the extra work of a proposal and determine whether longer speculative blocks actually improve visible throughput.

### Code review instructions

Read runner.rs from InklingDraft through commit_df2_taps, propose_only_device_body and the two final-token paths. Compare the shared qwen4_dflash2.rs calls. Use scripts/09-state.sh, 11-tests.sh and 12-safety.sh in order.

### Technical details

D03–D08 retain the derivation, SHA-256 digests and raw logs. A pre-tail release compilation started at 01:36 UTC. The final source in df-final was compiled separately from 01:42 UTC. Only the second tree includes the tail fix.

## Step 4: Measure the corrected release and publish the DFlash2 integration

**Commit** — 1d37473a9f3b20218b07df6ec9ec270a845068fb. The final tree contains the target-tail repair, updated help and tests. I excluded the earlier pre-tail release from all performance claims.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Price the new proposal with controls and publish the measurements after the milestone.

**Inferred user intent** — Understand how much of the advantage survives when moving from one familiar coding question to an interactive mix.

### What I did

- Counterbalanced the three CLI modes and ran both exact parity suites.
- Ran a new DSpark, DFlash2, DFlash2, DSpark HTTP crossover, each with a fresh server. Audited every arrival timestamp and digest against the previous plain control.
- Wrote a 2,935-word report. Verified local links, YAML, Pandoc parsing and both Mermaid diagrams in Chromium. Pushed only the article to go-go-parc and checked the remote main revision.

### Why

Keeping the final release identical across configurations avoids a comparison between old and new target code. Reversing the launch order reduces the influence of linear time drift.

### What worked

Two-run mean 124.93 tokens/s for DFlash2 versus 48.05 plain and 106.575 DSpark on tg128. The HTTP medians were 72.3961 and 66.0322 for DFlash2 and DSpark. All 36 response digests matched plain. The release parity suites produced 399/399 matching IDs with each drafter.

### What didn't work

An earlier binary lacked the final-step repair. It was kept separate. The 2.60 ratio on binary search did not generalize to the mixed prompts.

### What I learned

On these streams the number of rounds fell by 291 and the latency per round increased from 35.90 to 42.73 ms. Use post-anchor visible tokens for progress when the client can stop inside a block.

### What was tricky to build

The number of checked guesses differs even across the two DFlash2 coding launches. Their accepted counts and output are the same. Width calibration uses measured graph timings at startup.

### What warrants a second pair of eyes

Review the release hashes in 08-final-build.txt, then verify the event protocol in GB10-004 scripts/21-verify.py. Neither an average of medians nor a ratio of totals is the pooled request median.

### What should be done in the future

See GB10-006 for 40 prompts, GB10-007 for graph timing, GB10-008 for draft candidate retention and GB10-009 for cross-engine input boundaries.

### Code review instructions

Read the article first, then D09–D10, 13-release-cli.txt and 15-check.txt. Recompute the latter from the four raw launches. Confirm explicit draft selection in the server startup lines.

### Technical details

Vault commit 5547764a0f65e4d6c97ad61a39eaaef9b9e8cde1, file Projects/2026/12/13/PROJECT REPORT - GB10-005 - Native DFlash2 drafting for Inkling on DGX Spark.md. The remote and local main commit matched after the push. I left two unrelated untracked vault items untouched.
