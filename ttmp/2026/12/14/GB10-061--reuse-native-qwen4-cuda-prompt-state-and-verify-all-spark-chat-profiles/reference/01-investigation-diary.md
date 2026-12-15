---
Title: Investigation diary
Ticket: GB10-061
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Preserve reusable prompt state across single-user CUDA chat requests and verify the decision surfaces."
LastUpdated: 2026-12-14T20:14:54.630679866-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Trace the active loaders and reject an inaccurate checkpoint

I traced the reset path upstream and in the deployed tree. Two models needed attention for different reasons. I measured the actual service before editing the native runner.

### Prompt Context

**User prompts (verbatim)**

> we need caching across all models, in case you disabled / m issed that. like, i think that's what base lunaroute does? Also, do we use separate weights than lunaroute-local ? And iirc they also serve a decision model with the same weights?

**Assistant interpretation** — Audit all five serving profiles and close the gaps in cross-request reuse.

**Inferred user intent** — Improve interactive latency without changing the selected weights or the decision behavior.

### What I did

I ran the SSE replay across the five profiles and compared the two scoring APIs. I added two lazy snapshots to native Qwen4 and used Flint's existing checkpoint API before the last chunk.

### Why

A repeat can reuse the final hidden row. An extension needs a state that still agrees with the common token history.

### What worked

The first native build reduced repeated first output to 37.742 ms. The unchanged dense, routed and Inkling profiles already reported hits.

### What didn't work

A concurrent test could not create a CUDA context. The isolated rerun passed. The first candidate also changed a SystemOne probability and the synthetic test disagreed on logits.

### What I learned

Similar text can conceal a different likelihood. The serving adapter determines whether an existing engine even gets an opportunity to restore state.

### What was tricky to build

The draft rings and recurrent state change during generation while earlier global attention rows remain live.

### What warrants a second pair of eyes

Check the cold control with a fresh reset and check that shared scoring cannot overwrite a live chat checkpoint.

### What should be done in the future

Require a matching score and rerun deployment probes.

### Code review instructions

Compare 01-base.txt with 03-candidate.txt, then locate native_prompt_restore in 04-build2.txt.

### Technical details

The baseline is c7f0b78. The first candidate binary digest starts d820a670. See C01 through C03 for the exact runs.

## Step 2: Verify matching workloads and restore LAN service

I checked the synthetic comparison, reran all five profiles, and installed the tested build. I left Qwen4 active.

### Prompt Context

**User prompts (verbatim)**

> we need caching across all models, in case you disabled / m issed that. like, i think that's what base lunaroute does? Also, do we use separate weights than lunaroute-local ? And iirc they also serve a decision model with the same weights?

> when done, restart the services on bling
>
> ad load q4

**Assistant interpretation** — Audit all five serving profiles and close the gaps in cross-request reuse.

**Inferred user intent** — Improve interactive latency without changing the selected weights or the decision behavior.

### What I did

I committed 972a6da and verified the published code projection at 159392e. I verified the binary digest, retained the old executable and restarted the designated tmux session.

### Why

The comparison needed to control for the preceding inference workload. The installation needed to preserve the active endpoint and draft.

### What worked

All 12 CUDA unit tests and the dedicated integration test passed. All five HTTP replays matched baseline responses. Seed changes still took effect on a full hit.

### What didn't work

Two cold paths on the synthetic fixture differed by up to 0.0028719902. Even unconditional synchronization between chunks did not eliminate that effect.

### What I learned

Cold execution must have an explicit definition when comparing logits. Check how the runner was used before reset.

### What was tricky to build

An exact replay needs the final hidden row. A changed history can only use a retained common boundary on this native path.

### What warrants a second pair of eyes

Check the mode transition and the numerical effect of different histories before extending coverage.

### What should be done in the future

Measure Pi histories with stable templates and investigate the synthetic cold variation independently.

### Code review instructions

Read C04 through C06, inspect the four source digests in 08-build5.txt and run 09-check.py on the saved matrices.

### Technical details

The post-restart first output times were 14.468 ms for a repeat and 491.253 ms for an extended turn. The active profile has a 32768-token capacity.

## Step 3: Publish the Spark prefix cache study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Spark prefix cache investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I documented the two checkpoints, the decision scoring controls and the five-profile latency matrix.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-061 - Prompt reuse and shared decision scoring on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `da71e55b87693af9f5a651ff13360eb42afba338` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

The repeatable part of the investigation includes both the measurement method and the evidence against alternatives.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Review the cold controls and the state regions before changing the cache.

### What should be done in the future

Trace the remaining workload-dependent cold variance separately.

### Code review instructions

Start with `analysis/01-prefix-caching-and-shared-decision-scoring-in-the-five-spark-profiles.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show da71e55b8`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
