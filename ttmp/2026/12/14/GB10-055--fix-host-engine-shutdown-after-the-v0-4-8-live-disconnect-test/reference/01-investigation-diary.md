---
Title: Investigation diary
Ticket: GB10-055
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "A new default-feature regression finishes its HTTP request and then exits on signal 11. Trace the application resource lifetime and verify a minimal repair."
LastUpdated: 2026-12-14T17:45:30.95125073-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Trace a reproducible post-disconnect crash and correct the Vulkan owner order

The incoming live test completed its response, then crashed in a destructor. A clean upstream archive reproduced the same fault. Changing the existing owner's field order let both command buffers be released before the device. No HTTP assertion changed.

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

**Assistant interpretation** — Treat a release integration failure in another feature set as an actionable regression, then verify it independently.

**Inferred user intent** — Leave the review branch healthy in the default configuration as well as on Spark.

### What I did

Built with the compiler pinned by release CI. Ran the affected loopback test, obtained a symbolized stack without frame values, reproduced it on v0.4.8 and checked a small Rust enum. Reordered the five resources in [43ed07d](https://github.com/wesen/lunatic-local/commit/43ed07de0896ae25f42db94ab35f48ac8664dfef) and ran both the focused case and the complete server suite.

### Why

Runtime cancellation, response parsing and device lifetime are separate obligations. A successful response before process exit does not prove that cleanup succeeded.

### What worked

Upstream and integrated builds both showed the same late crash. The fixed executable passed the focused case, the whole 22-test suite and the paired teardown trace. Two record releases now precede the final device drop.

### What didn't work

The live test initially returned Cargo status 101 after signal 11. A debugger can itself exit successfully while the debuggee faults. I checked both program output and the inferior's status.

### What I learned

Named enum field destruction follows declaration order. Keeping copied Vulkan handles inside the graph does not extend the parent device lifetime. The first device in this test is only a temporary availability probe.

### What was tricky to build

I needed to distinguish the throwaway availability check from teardown of the server's owner. The follow-up request log separates the two. A watched free before the call can count an attempt that fails, so I retained the signal and exit status.

### What warrants a second pair of eyes

Verify application-specific graph and file mapping dependencies in [lib.rs](file:///home/manuel/code/others/llms/lunatic-local/crates/serve/src/lib.rs). Recheck that all record drops precede device release in [02-trace.txt](../scripts/02-trace.txt).

### What should be done in the future

Run the unchanged default-feature suite on other supported drivers during release qualification. Keep using the upstream reproducer.

### Code review instructions

Read S01–S03 and inspect [the failing stack](../scripts/00-stack.txt), [the compiler probe](../scripts/00-order.rs), [the order script](../scripts/02-order.gdb) and [the server suite](../scripts/01-suite.txt).

### Technical details

Ubuntu x86_64, Rust 1.90.0, build CI shaderc package. Branch a8ee69c plus the field-order patch. Focused run 1/1, server 22/22, no ignored cases. The Spark tests remain in GB10-054.
