---
Title: Investigation diary
Ticket: GB10-023
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Trace why two identical servers report different context capacities, then test the smallest reliable remedy."
LastUpdated: 2026-12-13T22:58:11.848717385-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Separate raw free bytes from the context estimate

The same Qwen4 server command admitted two different sequence lengths. The original trace established the service symptom. The next runs identified how the existing budget selector behaves on unified memory.

### Prompt Context

**User prompts (verbatim)**

> how does this compare to internet benchmarks ?
>
> do you think we can beat them?
>
> how does that compare to lunaroute's advantage on other hardwares? are we making the project proud?
>
> (yet)?
>
> ok, thn go for it.
>
> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> how far are we currently? big picture
>
> what do you think makes the difference? is it just the test dataset?
>
> you can also just clone the repos in ~/code/others/llms
>
> how are things going?
>
> big picture, where are we?
>
> before we can do a PR, what would you do? other models? what's next?
>
> what about other models, if we do want to do broad feature coverage? do you think we're at diminishing returns for Inkling rn?
>
> ok, continue keeping regular vault reports, and make sure we document our work so that we can benefit from the knowledge gained down the road for more models (and potentially coming back to inkling as we work on other models and find some promising avenues). ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Make the long-context results reproducible without modifying host memory settings.

**Inferred user intent** — Avoid reporting an empty response as a successful latency measurement.

### What I did

I recorded device integration and paired CUDA/OS memory readings after weights, compared the headroom computation with its constants, and exercised ordinary model reads. I extracted the existing host memory reader and used it only for the two context allocators on the integrated Spark.

### Why

Reclaimable file pages matter on this device. Reusing the raw CUDA counter for every purpose would lose this distinction, and changing it globally would change unrelated telemetry.

### What worked

Integrated was one. The host passed the unrestricted hierarchy test. The changed service advertised 32,768 and completed the two long prompts.

### What didn't work

Sequential reads alone did not force the intermittent 2,048-token cap again. The attempt to test two-slot Inkling with DFlash2 hit its single-slot restriction.

### What I learned

The raw CUDA counter tracked MemFree exactly after loading the weights. The host still estimated tens of gigabytes available for applications.

### What was tricky to build

Constrain the host estimate to integrated SM 12.1 and a visible unlimited cgroup. If system data is missing or the process is constrained, retain the old device estimate.

### What warrants a second pair of eyes

Check the visible cgroup walk and the unchanged headroom formulas. Report device-wide memory usage separately from process allocations.

### What should be done in the future

Use a controlled supplied counter to verify both policies and repeat the other affected path using the supported two-slot configuration.

### Code review instructions

Review A01–A05. Compare the admission lines with the accompanying raw OS counters. Inspect `Context::memory_for_slots` and leave `mem_info` untouched.

### Technical details

The original Qwen4 one-slot formula on this checkpoint needs 1,914,007,296 estimated bytes to support 32,768 tokens. The actual allocation is still performed by the CUDA driver.

## Step 2: Check the restricted path, both device clients and three server restarts

A control with a fixed low memory estimate demonstrates why the earlier request could become a 2,048-token context. The same low input is still used when the visible cgroup check fails. I verified the service-level result using multiple fresh launches.

### Prompt Context

**User prompts (verbatim)**

> how does this compare to internet benchmarks ?
>
> do you think we can beat them?
>
> how does that compare to lunaroute's advantage on other hardwares? are we making the project proud?
>
> (yet)?
>
> ok, thn go for it.
>
> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> how far are we currently? big picture
>
> what do you think makes the difference? is it just the test dataset?
>
> you can also just clone the repos in ~/code/others/llms
>
> how are things going?
>
> big picture, where are we?
>
> before we can do a PR, what would you do? other models? what's next?
>
> what about other models, if we do want to do broad feature coverage? do you think we're at diminishing returns for Inkling rn?
>
> ok, continue keeping regular vault reports, and make sure we document our work so that we can benefit from the knowledge gained down the road for more models (and potentially coming back to inkling as we work on other models and find some promising avenues). ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> what's the bench  / specs
>
> compared to OSTA
>
> what about the other models?
>
> why is cuda loader blocked?
>
> so it's actually just supporting qwen35?
>
> how much is ahead of us?
>
> what are current benchmarks against SOTA, and what's ahead of us?
>
> what's ahead of us?
>
> when do you think would you decide to stop?
>
> ok, continue

**Assistant interpretation** — Validate the context change with a controlled input and the second native consumer.

**Inferred user intent** — Keep model capacity, generation behavior and system-wide memory accounting distinct.

### What I did

I saved A06–A08, added the admission and reply checker and compared the recorded one-slot estimates with the later indexer allocation changes.

### Why

Uncontrolled OS caching did not consistently recreate the original symptom. Substituting one estimate allows the exact branches to be tested without disturbing the machine.

### What worked

Original and restricted controls admitted 2,048. Integrated admitted 32,768. Qwen4 and Inkling advertised the requested lengths and answered both retrieval questions across all four starts.

### What didn't work

The actual free count at the original failure was never recorded. Both concurrent Inkling replies differ from their serial controls and need an independent investigation.

### What I learned

The admission check and the slot scheduler are separable. A successful long prompt confirms capacity, while emitted text requires its own comparison.

### What was tricky to build

The fixed component changed after the indexer work. I preserved the threshold at each source revision and kept the estimator values separate from the hardware reading.

### What warrants a second pair of eyes

Review container visibility and the saturation reserve. The visible hierarchy has no finite limit on the tested host.

### What should be done in the future

Recheck the budget after changes that retain large state per physical slot. Keep the serial and parallel Inkling probes separate.

### Code review instructions

Start with `db46631`, `06-controls.txt` and `09-verify.py`. Inspect A01–08 and the change in `4c71f2f`.

### Technical details

Three Qwen4 launches completed 57 responses and the two-slot Inkling run completed eight. The tests use the reports from `/v1/models` and the exact long-answer controls.

## Step 3: Publish the shared memory admission study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the shared memory admission investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I derived the Qwen4 threshold from the versioned worker and documented the device, cgroup and model decisions. I included the unsuccessful natural reproductions, controlled substitution and service evidence.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-023 - Choosing a context length on the shared memory of DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `fa4842a6bc4cbec7705521898118355b4e56d96f` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The raw free reading at the original incident was unavailable. Forced inputs demonstrate the mechanism. They do not identify the exact historical measurement.

### What I learned

Files read while loading can reduce free pages even though a large reclaimable pool remains.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the limit of visibility in cgroup namespaces and the distinction between a budget and successful device allocation.

### What should be done in the future

Remeasure the fixed term whenever the number or shape of per-slot buffers changes.

### Code review instructions

Start with `analysis/01-qwen4-context-admission-and-available-memory-on-a-gb10.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show fa4842a6b`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
