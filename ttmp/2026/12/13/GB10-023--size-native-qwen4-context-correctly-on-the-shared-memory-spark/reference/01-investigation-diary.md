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
