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

## Step 2: Reproduce the dependency race and recover matching output with four waits

The unchanged release became repeatable on both families with programmatic overlap disabled. Four explicit waits eliminated incorrect dot products in the graph probe and restored both models to the serialized evidence on all 88 responses.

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

**Assistant interpretation** — Turn the new release's repeatability failure into a small arithmetic test and retain the performance benefit where possible.

**Inferred user intent** — Avoid reporting high throughput for wrong work.

### What I did

Compared eight servers with PDL on and off. Ran the captured writer control on both source versions, integrated the same waits as the already ordered paths, added a graph regression with the real normalization kernel and repeated the full server comparison.

### Why

A launch signal is insufficient to establish a dependency on the previous grid's memory writes. The inference discrepancy appeared when upstream introduced more such signals.

### What worked

All 17 Rust tests passed. The graph probe went from 5,947 erroneous results to zero. Every post-change HTTP response matched its corresponding serialized control. Flint improved 5.19% with overlap restored.

### What didn't work

Serializing all QSC work cost Flint 5.53% on the initial pair and did not make either model identical to the earlier release. The synthetic reducer's first assertion relied on a consumed newline. I changed it to compare complete lines.

### What I learned

An exact unit-input dot product detects partial writes without a tolerance. Even without the artificial delay 827 wrong results were measured on the original.

### What was tricky to build

The one-row functions selected for narrow routing matrices had different dependency coverage than the four-row functions. All six are needed in the test, including the two negative controls.

### What warrants a second pair of eyes

Read the first activation load in each consumer and the actual producer in `flint_ops.cu`. Check whether the evidence allows any claims about prefill. This study isolates only the overlap defect.

### What should be done in the future

Check the older dense NVFP4 arithmetic switch and the repeated prefill results. Use integrated tests for releases that also change prompting.

### Code review instructions

Review `7459eb3` alongside D04–D06 and the minimal `02-depend.cu`. Verify the recorded hashes using the files at that commit.

### Technical details

One Spark, one stream, 2,048 input columns and 256 outputs. Synthetic M=1,4 and all M=1..4 in the Rust regression. Per condition, two fresh server launches contain eleven queries each.

## Step 3: Separate cross-release arithmetic changes from repeated-response instability

After the dependency repair the same program gives repeatable greedy answers. Flint still produced different answers from the version before the rebase. Selecting the older dense arithmetic restored all eleven earlier responses on each of two runs.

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

**Assistant interpretation** — Identify remaining cross-release output differences after ordering the GEMV readers.

**Inferred user intent** — Give future maintainers a control that separates arithmetic changes from a correctness bug.

### What I did

I ran ten prefill comparisons and four additional HMMA comparisons. I repeated the HTTP series with the same release and the dense selection changed, then matched every saved request hash and completion.

### Why

The hidden numerical result of a different dot product can alter a close greedy choice. A stable difference across builds warrants a different diagnosis from disagreement within an executable.

### What worked

Flint reproduced 11/11 older responses twice with HMMA, compared with 1/11 under the default. In Qwen3.6 the older prose abbreviated a phrase. The revised spelling explained the only three differing rows through the cap.

### What didn't work

All fourteen 512-token prefill cases still matched nine of sixteen generated positions. The first HMMA reduction skipped the first label and failed a count check. I repaired the line boundary and checked the original summary byte for byte.

### What I learned

Prompt ingestion parity, repeatability and release equivalence require separate observations. The performance effects also change with request content.

### What was tricky to build

The first benchmark series and second series have different default speeds. I retained both rather than normalizing the two alternatives against the fastest default.

### What warrants a second pair of eyes

Review the dense dispatch preconditions, the request-level comparison in `06-drift.py` and the limited number of distinct prose prompts.

### What should be done in the future

Leave HMMA available through the existing switch. Collect a larger quality comparison before a model-specific policy change.

### Code review instructions

Read D05 and D06 for the exact-device test first, then D07 and D08 for different kinds of equality. Reproduce both reductions from the scripts directory.

### Technical details

The repaired build uses `7459eb3` over the pinned earlier source. The two HMMA pairs measured +1.532096% and +8.906475% in per-process median response rate on different outputs.

## Step 4: Publish the Flint and Qwen3.6 dependency study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Flint and Qwen3.6 dependency investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I connected CUDA Graph replay and PDL ordering to the exact 2,048 dot product. The article reports both numerical and service controls and examines remaining differences between releases.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-052 - Diagnosing a CUDA dependency race in Flint and Qwen3.6 on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `d40d7b94c3e772436d5215229131eceb51fe14fb` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The observed PDL gain is clear for Flint in this series. Qwen3.6 timing is sensitive to the reference. The prefill and step comparison remains 9/16.

### What I learned

A scheduling trigger and a data dependency wait have distinct responsibilities. Local waits retain beneficial overlap elsewhere.

### What was tricky to build

The older Flint answer set was recoverable by choosing the older dense arithmetic. It is important to report that result separately from the PDL correction.

### What warrants a second pair of eyes

Confirm all six dispatch symbols and the graph capture. Check comparison of reasoning-channel digests separately from the visible text.

### What should be done in the future

Use independent prompts and fixed histories to test arithmetic drift without enabling unsynchronized reads.

### Code review instructions

Start with `analysis/01-diagnosing-divergent-greedy-output-after-the-cuda-launch-changes.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show d40d7b94c`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
