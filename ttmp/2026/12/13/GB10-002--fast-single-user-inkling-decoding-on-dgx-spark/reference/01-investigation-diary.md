---
Title: Investigation diary
Ticket: GB10-002
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-13T19:27:15.429221839-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Verify the models and integration points

Opened the implementation series after reviewing GB10-001. The shared checkout started clean at 3674a59, eight documentation commits past upstream 3b3fc97. I isolated new Spark work from the previous instrumented checkout.

### Prompt Context

**User prompt (verbatim)**

> ok, Create a new docmgr ticket + Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
> Every time a new significant milestone/feature needs to be built as you go, create a new tickeet.
>
> Then, implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Follow-up instructions (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

> make sure to keep all scripts and other important data to retrace your steps / keep track of benchmarks as we go, so we don't forget that information

**Assistant interpretation** — Produce and deliver the intern guide first. Implement the GB10 plan using the shared checkout and an isolated Spark copy. Preserve the evidence for each ticket and publish each completed report.

**Inferred user intent** — Improve real single-user generation without losing track of output correctness or confusing unrelated benchmark protocols.

### What I did

- Used `docmgr status --root "$PWD/ttmp" --summary-only` and created GB10-002, the guide, logbook and this diary. The enclosing workspace config points to another project by default.
- Ran `mktemp -d /tmp/lunatic-gb10-dev.XXXXXXXX` on the Spark and `git clone --quiet --local /tmp/lunatic-gb10.owaSPL0F/repo repo` from the new directory. Verified `git -C repo rev-parse HEAD`.
- Inspected `CudaEngine::open_auto`, `InklingCuda`, Qwen's DFlash2 runner and CUDA code. Compared the public DFlash2 config and tensor header with native Inkling. Archived `scripts/00-inputs.sh` and `00-inputs.txt`.

### Why

The shape of the native feature vector and the semantics of its visit IDs determine whether the existing DFlash2 implementation is reusable. The engineering scope depends on that answer.

### What worked

The four feature indices match. Config and header show 81 tensors and a 2304 by 9216 context projection. The public loader patch requires the post-final-norm feature and a softcap after the selector correction. The scratch clone is clean at the measured revision.

### What didn't work

The local clone printed “warning: source repository is shallow, ignoring --local” and “warning: --local is ignored”. The first `curl --range 0-65535` probe closed its reader after the header and printed “curl: (23) Failure writing output to destination”. The recorded script drains the pipe and exits cleanly. The web reader could not retrieve raw config.json, but public HTTPS from the Spark worked.

### What I learned

The existing selector walk emits token IDs but no confidences. Inkling needs those for width selection. Its head ratio is four compared to eight in the existing ring-attention launch. The native server path presently passes None for the draft directory.

### What was tricky to build

The kernel uses a position after state advance for a dynamic commit, but a start offset for prefill. Captured taps are separate buffers. Verify these conventions before adapting the existing code.

### What warrants a second pair of eyes

Review the real-vocabulary limit, visit mapping, causal setting, and aliasing of dynamic input and output storage. Published numbers from different engines are context only.

### What should be done in the future

Deliver the design to reMarkable, then start device support and parity tickets. Compare greedy output IDs before optimizing acceptance.

### Code review instructions

Re-run `bash ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/00-inputs.sh` at a matching clean root. Compare the pinned header fields and hashes. No model weights are tracked.

### Technical details

Spark workspace `/tmp/lunatic-gb10-dev.lxr1jNC4`. Reference model `incoai/Inkling-2-Mini-DFlash2` at `4f9088ea66c21f2b99ed657d1941c306b03e84d2`. Public reference code was read as text only.

## Step 2: Deliver the design and open the native port

The first design is ready for review on reMarkable. The technical guide follows one greedy round, specifies invariants for the target and both drafters, and works out the cost of proposed widths. Its baseline is frozen. Later results go in the running record.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Complete the first guide and begin implementation with a separate native module ticket.

**Inferred user intent** — Keep a readable offline reference as well as an evolving evidence record.

### What I did

- Linked five files via `docmgr doc relate`. Confirmed `docmgr doctor --root "$PWD/ttmp" --ticket GB10-002 --stale-after 30` passed.
- Checked the 4,478,976-byte expert example and width calculation with integer and floating point arithmetic. Counted 12 fenced examples.
- Ran `remarquee upload bundle "ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/design-doc/01-implementing-and-measuring-speculative-inkling-inference-on-gb10.md" --name "GB10-002 - Faster Inkling inference on DGX Spark" --remote-dir "/ai/2026/12/13/GB10-002" --toc-depth 2 --non-interactive`.
- Opened GB10-003 for the Spark module selection and build tests.

### Why

The user requested a deliverable before implementation. A successful cloud transfer makes this particular design revision available independently of the changing checkout.

### What worked

The uploader returned `OK: uploaded GB10-002 - Faster Inkling inference on DGX Spark.pdf -> /ai/2026/12/13/GB10-002`.

### What didn't work

The optional plain-text word count via `pandoc -f markdown -t plain` warned “Could not convert TeX math” for the selector sum and expected-progress fraction. The terminal plain output retains TeX for those equations. The bundle command succeeded.

### What I learned

The exact build key is separate from the numerical capability, and the desktop assumptions extend to integration tests. Packaging and capabilities need distinct checks.

### What was tricky to build

A stored timing can be a graph warm-up, a synchronized verifier, a CLI loop or a user's whole request. Each has a separate denominator. I kept all four boundaries explicit.

### What warrants a second pair of eyes

Check the mapping of post-normalization features during the implementation. The reference describes their meaning, while the integration must supply the actual tensors.

### What should be done in the future

Use GB10-003 for the clean build logs and GB10-004 for the first unequal prediction. Update the parent with each milestone.

### Code review instructions

Read sections 1, 5 and 8 for correctness review. Sections 3 and 6 identify the build and integration sites. Cross-check the pinned draft header against scripts/00-inputs.txt.

### Technical details

The local checkout still differs from upstream only in research documents at the starting revision 3674a59. Engine work is isolated in subsequent commits.

## Step 3: Reconcile direct decoding, first-event latency and full requests

Several feature tickets answered the original single-user question from different measurement boundaries. I reconstructed B03–B08 from the committed scientific logs so a reader can see both positive and negative results.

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

**Assistant interpretation** — Keep cross-model learning explicit and decide when another Inkling attempt is warranted.

**Inferred user intent** — Keep enough context to revisit performance work after other model families reveal new opportunities.

### What I did

I linked the Inco work, the exact controls, forty-question study, graph analysis, projection candidates, long-context checks, independent engine comparison and prefix snapshots. I checked the denominators with `02-check-record.py`.

### Why

Direct decode, first event, pooled decode and category medians have different numerators or denominators. A single cumulative speedup overstates what users see.

### What worked

The 22-link audit and eight ratio reconstructions passed. The original survey’s published vault commit is included in origin/main. Its legacy ticket is now closed in `df1065d`.

### What didn't work

Grouped controller projection reduced the device cost, but replicate throughput differences were larger than the observed change. The static prior and prefix restoration showed substantially clearer effects.

### What I learned

The matched-template test gave the same input IDs in two engines, yet 39 response digests differed. Native generated 24,184 tokens and vLLM 23,684. The measured speed gap includes output-selection effects.

### What was tricky to build

Each short trial uses repeated prompts. More launches on those prompts improve stability estimates without creating new task coverage.

### What warrants a second pair of eyes

Review the original full and compact paired runs before attributing speed to the prior. The old full-head baseline also changes slightly between sessions.

### What should be done in the future

Test the Qwen4 reduction on Inco's noncausal grouped heads in GB10-036. Keep concurrent-service findings separate from the original single-user target.

### Code review instructions

Start with B03–B08. Follow each link to a feature record and reproduce aggregate arithmetic with `python3 scripts/02-check-record.py` from this ticket.

### Technical details

The transfer target has five layers, 32 query heads, 8 KV heads and 128 components per head. The attention window holds 2,048 context positions and the model is noncausal over the proposal positions.
