---
Title: Diary
Ticket: DC-029
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and publication history for DC-029."
LastUpdated: 2026-12-20T18:54:00.951629595-05:00
WhatFor: "Trace the evidence and open work behind the guide."
WhenToUse: "Use before changing the verification loop or its state ownership."
---

# Diary

## Step 1. Estimate the recoverable time between consecutive rounds

I traced device acceptance, target state commitment and preparation of the next draft. I then charged only the second launch gap of each nonoverlapping pair within a warmed request. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Assistant interpretation** — Write and deliver the guide for DC-029 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `crates/cuda/src/host.rs` and `crates/cuda/src/qwen4_runner.rs` with the other sources linked in the guide.
- Ran `python3 ttmp/2026/12/20/DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/scripts/01-pair-bound.py`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

The device already advances the cursor and prepares another proposal. The remaining host dependencies include callback delivery and dynamic shortlist updates.

### What worked

Across 244 traced graphs, 120 pairs had 2,522,080 ns of potentially removable delay. Only 92 pairs shared a realized width. The fixed-work gain bound for the recorded pairing is 0.039664 percent. The CPU completion-ownership test passed. Every graph sequence aligned with its archived record and the total time matched the earlier reducer.

### What didn't work

No execution failures in the final ticket experiment. A fixed-width pair would have a new schedule. Remeasure the opportunity on that control before investing in production code.

### What I learned

The field named d_accepted includes the bonus token. It advances the physical cursor by the produced count, which may exceed the delivered count.

### What was tricky to build

The record is reused each round. A paired graph needs two distinct output records, saved inputs and separate logical cursors. A second completed block may have no delivered IDs.

### What warrants a second pair of eyes

Review the graph-captured addresses and dynamic shortlist semantics before building a pair. The measured estimate belongs to the original schedule.

### What should be done in the future

Refresh the timing bound with matched traces and document the decision to prototype or stop. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-executing-bounded-speculative-rounds-on-the-gpu.md). Inspect [the probe](../scripts/01-pair-bound.py) and compare the saved output. An existing baseline check is `cargo test --offline --locked -p cuda --lib completion_tracks_writer_and_entry_position`.

### Technical details

Measure first with DC-025. Reuse DC-026 device state for a bounded experimental continuation. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-029 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-029 GPU speculative decoding.pdf -> /ai/2026/12/20/DC-029
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Refresh the timing bound with matched traces and document the decision to prototype or stop.


## Step 3. Run a paired workload through the existing timeline

I added the fixed-width control before changing the model loop. The decision requires a timing budget on the same model, prompts and output lengths as the experimental pair.

### Prompt Context

**User prompt (verbatim)**

> Implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After eac ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).
>
> Use subagent if appropriate

**Assistant interpretation** — Implement and measure DC-029, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I added an optional JSON panel of named first turns to `--study-gaps`, preserved the original three default cases, and paired Native with Fixed(4) per prompt. The run script uses the DC-011 digest verifier, the frozen test split and the DC-010 CUPTI exporter.

### Why

A replay trace with variable widths cannot predict the launch gaps for two fixed-width rounds. The direct arm also tests whether the use of graphs changes the result.

### What worked

The release executable compiled on bling in 43.18 seconds. The pinned digest resolved 480 questions. The validation routine accepted every historical graph, direct and profiled request. A Python gzip and JSON round trip succeeded.

### What didn't work

The previous reducer keyed repeats only by case. It would incorrectly compare different schedules. I now key by case and policy and separately report IDs across policies.

### What I learned

The physical anchor belongs to the last produced ID. On terminal overrun it may be absent from the delivered sequence. The reducer checks it against the output only when the two counts agree.

### What was tricky to build

Work from another ticket is running on the same device. I built from an isolated archive of `fb032ae` with just the CLI changes overlaid. No shared server was restarted.

### What warrants a second pair of eyes

The workload uses a fixed number of draws. An HTTP completion that honors a stop token can be shorter, even for the same first turn.

### What should be done in the future

Run all three arms after DC-025 releases the GPU. Compare the favorable all-gap sensitivity bound to the documented 3/103 decision threshold.

### Code review instructions

Read `gaps.rs`, `03-profile.sh` and `04-bound.py` in that order. Review the strict validation before the timing arithmetic.

### Technical details

`cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda`. Context 4096, chunk 512, one slot. Controls include cold, prime, forward, reverse and one callback refusal per schedule.


## Step 4. Bound the gain on fresh graph and direct runs

I completed the measurement gate on the Spark. The width-four control can recover at most 0.036833 percent by pairing adjacent graphs. It does not meet the requirement for a continuation prototype.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-029, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I ran `03-profile.sh` in tmux in the isolated build tree, with the frozen DC-011 input, Qwen4 and DFlash2. I downloaded the reduced GAPS records and CUPTI intervals. I ran `04-bound.py` locally and compared the result with the measured output using `diff`.

### Why

Counting all graph launches would include prefill transitions, host work that remains necessary and the first launch of each pair. The pair estimate excludes those first launches. The sensitivity calculation deliberately charges every gap as a second, more generous test.

### What worked

182 generations per arm matched on the recorded work and output attributes. All 13 prompt pairs produced identical warm IDs across the two width policies. There were 3,815 graph records including setup, 1,188 warm adaptive rounds and 1,336 warm fixed rounds. The local reduction reproduced the output exactly.

### What didn't work

Nsight reported that CPU context switch tracing was unsupported. The configured measurement uses CUDA runtime correlation, graph intervals and ordered stream markers. All required joins succeeded. Three adaptive cold schedules differed from their warmed repetitions despite identical IDs.

### What I learned

Questions 122, 156 and 342 each used one more round cold than warm. Cancellation on the first verification callback withheld 36 physical outputs across 26 schedules in the replay arm. Output count alone would miss both differences.

### What was tricky to build

The available interval before each second graph averaged 19.738 microseconds under Native and 17.632 under Fixed(4). The worker would have to preserve two records and keep future state valid in that budget even to break even.

### What warrants a second pair of eyes

Check that the numerator and denominator come from the same profile and that pairing starts anew for every request. The worst sensitivity estimate combines independent measurements for an intentionally favorable upper estimate.

### What should be done in the future

Retain warmed graph replay. Reopen the continuation question only if another workload or architecture exposes sufficient delay. The conditional task is recorded as inapplicable at this bound.

### Code review instructions

From the checkout root run `python3 ttmp/2026/12/20/DC-029*/scripts/04-bound.py ttmp/2026/12/20/DC-029*/scripts/trace` and compare with `trace/result.txt`. The script checks positions, transition counts and exact output IDs before charging timings.

### Technical details

The native sum was 11,368,960 ns / 29,800,495,523 ns. The fixed sum was 11,496,032 ns / 31,223,014,344 ns. The larger sensitivity fraction was 0.16006% of elapsed time. The target throughput improvement of 3% requires 3/103 of elapsed time. I did not implement a two-record graph.


## Step 5. Publish the timing analysis

I wrote the standalone report after the measurement commit `dabf51c` and pushed it to the go-go-parc project folder.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-029, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

I derived the pair bound, described the emitted and retained sequences, separated setup from warmed durations, and checked the three cold exceptions against the raw records. I verified the Markdown, frontmatter, wiki links and the remote reference.

### Why

A reader needs both the observed time between dependent graphs and the required throughput improvement to evaluate the decision.

### What worked

Vault commit `1b747e21967b70a39d18923fb7921631b045da79` matched `refs/heads/main` on origin. All three internal report references resolve.

### What didn't work

A text-only claim of equivalence would have overstated these records. I revised the explanation to state what the profiler cannot verify.

### What I learned

The decision is about eliminating launch transitions at fixed work. A policy that evaluates fewer positions would need a different denominator and semantic checks.

### What was tricky to build

The raw Nsight database includes irrelevant activity. I retained only the intervals needed by the join, the three request streams and the deterministic reducer output.

### What warrants a second pair of eyes

The reported rate after first output differs in definition from HTTP completion throughput. Keep these labels attached to each measurement.

### What should be done in the future

Use the comparison protocol when a different host or model changes the exposure.

### Code review instructions

Read the section on controls and the table of charging assumptions in the [published report](https://github.com/go-go-golems/go-go-parc/blob/1b747e21967b70a39d18923fb7921631b045da79/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-029%20-%20Measuring%20the%20value%20of%20two%20consecutive%20Qwen4%20verification%20rounds.md). Re-run the offline reduction and review `03-profile.sh` before collecting a new series.

### Technical details

The report is `Projects/2026/12/20/PROJECT REPORT - DC-029 - Measuring the value of two consecutive Qwen4 verification rounds.md`. The source implementation and timing data remain in this repository.
