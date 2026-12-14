---
Title: Investigation diary
Ticket: GB10-009
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Reconcile published and local Inkling requests, isolate the effect of template changes and compare model execution on the same Spark."
LastUpdated: 2026-12-13T20:58:39.369546979-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Reproduce the published runtime and compare the exact input histories

I wanted to distinguish the effect of the question set from the effect of the prompt the model actually receives. The independent arm ran the pinned vLLM recipe on the same GB10 with the same target and draft files.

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

**Assistant interpretation** — Recover the source definition of each result, reproduce the independent engine locally and answer status questions with controlled measurements.

**Inferred user intent** — Determine how much of the apparent gain is attributable to the workload, the renderer or the inference path, and make the result independently reviewable.

### What I did

Cloned the three repositories requested for local study. I checked the image manifest, model files and overlay SHA-256s, ran the isolated vLLM service and recorded per-request counter changes, raw prompt IDs and generated IDs. I alternated a pair of local input formats with three policies. Finally I used a temporary OpenAI stream patch to compare both public workloads with checkpoint framing.

### Why

Question bytes and settings alone leave room for different template endings and token accounting. Replaying on the same machine also controls the GPU and driver.

### What worked

All nine vLLM response hashes matched the public stock rows and both clean reproductions. On the identical short prompts the checkpoint-formatted native diagnostic build scored 89.1173 compared with 81.4574. The longer runs gave 102.875 compared with 84.425. All 54 within-engine direct generations matched their own plain histories.

### What didn't work

The old published summary field undercounted matching hashes. The native checker also tried to read missing vLLM cache details. I preserved the incomplete output and changed the common summary to use only fields present in both engines. The two runtimes still generate different continuations.

### What I learned

The preopened thinking channel moves two token evaluations across the prefill boundary. On prose alone the adaptive run changed from 53 to 42 rounds when the model generated those markers itself. The direction reversed for code. The wider comparison also exposes the effect of the short prefilled thought at zero effort.

### What was tricky to build

I needed a fresh counter delta around each vLLM request. Some counters include work past the generation cap. I counted emitted tokens from usage separately. A nonstream token-ID query was kept out of the latency and throughput samples.

### What warrants a second pair of eyes

Check the actual checkpoint-format prompt IDs in R03, the difference between raw nonstreaming and parsed streaming output in R04, the category weighting and any concurrent CPU compilation. The checkpoint patch is for a controlled one-turn comparison only.

### What should be done in the future

Run the 49 measured streams with a one-token control, force both engines' histories through the same draft network and test the compact proposal with matching boundaries.

### Code review instructions

Review the hash comparisons and launch arguments in `01-inputs.sh` to `03-vllm.sh`. Inspect one `IDS` row and the corresponding `PROMPT` lines. Run `06-reconcile.py 04-boundary.txt 05-matched.txt` from scripts. Relate the changes to `render_chat_inkling_effort` and `drive_openai_chat_stream`.

### Technical details

The model folder, image identifier, source commits, service settings, UTC intervals and raw logs are recorded in R01–R04. The temporary trees restored their Rust sources. vLLM exited and its disposable container was removed.

## Step 2: Separate matched questions from different generated sequences

The benchmark inputs can be made identical while the generated sequence still changes the cost. I measured this effect directly by forcing two histories through one local draft engine. A separate pass then verified all forty longer inputs token for token.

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

**Assistant interpretation** — Test how much of the observed difference comes from the input, the generated text and the per-round work.

**Inferred user intent** — Report a credible comparison with the public engine while preserving the default user experience.

### What I did

- Measured the plain decoder using the same disposable checkpoint framing. Repeated the streaming tests with the compact proposal head.
- Used the prior position-by-position trace harness to measure proposal coverage on the vLLM history and our greedy history.
- Reconstructed each input with the repository renderer, then obtained vLLM's raw prompt IDs from the pinned runtime. Checked the earlier lengths against these fresh records.

### Why

An input can have the same length and still carry a different effort token. The output path also affects expert choice and proposal success after the first differing token.

### What worked

All 40 longer prompts and the three short input sequences matched. All 49 local responses matched local plain. On code, switching only the history decreased replayed passes from 55 to 34. The reverse effect on prose added 11.

### What didn't work

The initial round cross-check differed by one when a final single-token target call went through the uncounted tail path. The reducer now accounts for that final call. vLLM and native digests still differ on 39/40 longer questions.

### What I learned

The 94.59 short median and 106.5125 category mean describe diagnostic settings. The normal template on this release scores 74.99 and 108.6, with very different output lengths.

### What was tricky to build

vLLM can group tokens in a single event. We use the same usage-based estimator and retain timestamps for both. Nonstream ID capture is kept separate from timed requests.

### What warrants a second pair of eyes

Check the role marker removal and limits of `05-matched.py`. It is deliberately absent from the production renderer. Verify the single-token correction in `08-progress.py`.

### What should be done in the future

Use both history paths before attributing an improvement to a faster GPU implementation. For other models include a workload where the output is constrained to the same short answer.

### Code review instructions

From scripts, run `python3 08-progress.py` and `python3 10-check-ids.py`. Recompute the full comparison using R07, then inspect the per-question changes as well as the pooled medians.

### Technical details

The forced trace used 954 anchors. R08 captured 3,870 IDs in each implementation. All raw observations are retained with their configuration.

## Step 3: Publish the matched-input study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the matched-input investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I separated the short pooled rate, the longer category means and the forced-answer experiment. I kept the release template comparison separate and gave the independent runtime its exact input and digest results.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-009 - Why the same Inkling prompts give different speculative decoding rates.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `474bf7750e7692ea74f7a42a6fc9e77d720bc9fb` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

A different continuation can reverse a runtime comparison on a single question even with identical inputs.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Review the single-token tail in the pass count and the distinction between reconstructed prompts and a live trace. The alternate renderer is for diagnosis only.

### What should be done in the future

Use full prompt IDs, channel-aware hashes and response timing in subsequent model comparisons.

### Code review instructions

Start with `analysis/01-separating-prompt-construction-from-inference-cost-on-one-gb10.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 474bf7750`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
