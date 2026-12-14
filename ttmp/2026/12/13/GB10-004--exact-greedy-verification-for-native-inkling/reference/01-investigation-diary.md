---
Title: Investigation diary
Ticket: GB10-004
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Find the first numerical divergence when the same target sees a single token or a speculative block. Check token IDs, state and latency after a repair."
LastUpdated: 2026-12-13T19:40:23.808101076-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Trace the failing input and choose the reference arithmetic

I repeated the earliest known divergence using the full native checkpoint. The probe narrows the first observed difference to the global attention output at the sixth visit. I tested both ways of making the arithmetic consistent and retained the version that preserves the original greedy answer.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Explain and repair the discrepancy before using token rates to rank optimizations.

**Inferred user intent** — An optimization should preserve the target's answers. Save enough evidence to detect when two new paths agree only because both have changed.

### What I did

- Created GB10-004. Looked up the TLS fixture, `decode_m1_device_body`, `verify_bs_device_body`, `run_layer_gpu`, the two GQA launches and reduction layouts. Read `gemm_bf16_mode` and `launch_w8a16` dispatch logic for competing explanations.
- Tested the text transformation against temporary copies of runner.rs and perf_inkling.rs under the ticket's ignored scripts/scratch. An exact-count check guards each instrumentation insertion. The disposable Spark probe checkout is built from `git archive HEAD` plus changed files.
- Ran `01-run.sh tr-first control`, `01-run.sh tr-attention attention` and `01-run.sh tr-simt simt` on bling.local in sequential tmux sessions. The logs contain paired ID vectors and all the inspected source digests. Staged raw row comparisons, per-stage hashes and exact first errors in 03–05.
- Ran `python3 scripts/06-check.py` over the retrieved runs. P01 through P03 give the inputs and observations in the [experiment record](02-experiment-log-and-numerical-results.md).

### Why

A one-row prompt followed by an arbitrary repeated proposal forces a common anchor. The first prediction cannot depend on any proposal. The matching width-one verification controls for the alternate state-saving path. Reading the actual greedy result keeps the matrix and head dispatch unchanged.

### What worked

Anchor 12, plain 157444, verification width 1 also 157444, wider blocks 149917. At visit 5 the first attention difference involved 559/3072 values. Mapping global verification to one x block coordinate per query row preserved all five original plain sequences (399 IDs). For every tested width all 289 captured row hashes matched the original plain execution.

### What didn't work

Disabling the global SIMT branch gave 5/5 internal agreement but changed the TLS and storage answers. It would have satisfied the original pairwise test by changing the reference. The old parity CLI returned success even on 3/5. It now identifies the first index and returns an error on mismatch.

### What I learned

The existing GQA-3 SIMT kernel already computes q_pos from blockIdx.x and stores a per-row partial. Its split reduction understands the 0x20000 flag. No new CUDA implementation is necessary for this repair.

### What was tricky to build

The trace allocates a temporary buffer and synchronizes for every tapped row, so it can only run in the uncaptured body. A flag limits it to the exact comparison. Later calls use the normal graph paths. The driver launch geometry is otherwise identical.

### What warrants a second pair of eyes

Review the effect on global KV traffic at long contexts. A different tiling could recover inter-row reuse if it preserves the same reduction order. Verify the separate local window in a continuation experiment.

### What should be done in the future

Test a GQA-3 fixture against the former dispatch, then the full native server and live continuation when the drafter is wrong.

### Code review instructions

Review first unequal row in 03-first.csv, the old and new TLS IDs in the three logs, and the comparisons in 06-check.txt. In the source, check all three edits to the global attention branch together with the per-token indexing in inkling2_attn.cu.

### Technical details

Probe timing is discarded. Clock times in diagnostic logs include model initialization and host synchronizations. The persistent results are the raw text, SHA-256 per row, positions and deltas. Raw BF16 byte arrays live in tr-first, tr-attention and tr-simt in the isolated Spark directory.

## Step 2: Check forward state across the moving attention window

After global attention matched I added a controlled sequence of forced acceptance cases. A hidden difference survived a completely correct output prefix. The local kernel now derives both its tile origin and its effective split count from each query's own position.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Test the actual state transition beyond short prefix equality.

**Inferred user intent** — A longer follow-up must be as trustworthy as a one-turn short reply. Preserve negative results.

### What I did

- Added the rank-64, 3:1 GQA fixture using real device captures. Patched only the predicate in a disposable copy for the negative control. Ran 07–09. Committed the isolated global change and data at 98eb5b4.
- Ran the full-model continuation test at six lengths. Compared every ID, post-round position and four subsequent M=1 decisions with a serial reference. Read the local tile calculation and split reduction, then changed both in the single-slot Spark path and repeated the exact test.
- Started release builds using `10-release.sh` and `13-row-release.sh rows` in separate tmux sessions. Built the HTTP client, checked Bash syntax and tested Python monotonic nanosecond stamps locally and on Spark. The server canary answered 408. Queued the release measurements in `17-release-sequence.sh`.

### Why

The original five fixtures never move a 1024-key local window. With multiple verification rows, its left edge used to stay at the first position while masking later scores. This changes tile membership even if the mathematical mask is the same.

### What worked

The actual production controller rank is 64. With the old global branch the new small test failed at tap 2 column 0. With the new branch it passed. The full-model continuation result improved from 15/24 to 24/24 after the local change. All subsequent checks use the new state and original plain reference.

### What didn't work

The first toy rank 16 run disagreed at tap 2 column 5. Six geometry controls in 08-geometry.txt showed why it was an incomplete proxy. See P05. The raw log had an extra final blank line, flagged by `git diff --cached --check`. Removed only that blank line. Original SHA-256 09e2c03a13950e9875e05a063ea1ecc9aa655bb852c2f8cf5ae378587fc7b9f6. Full-model P06 failed for nine cases, including one where all 25 IDs agreed and the continuation did not.

### What I learned

Testing controlled rejection depths matters. Every forced first-position rejection agreed even with the broken local verifier, because it never retained a second row. The mismatch after complete acceptance identified a valid-prefix state issue.

### What was tricky to build

The CUDA z axis also indexes independent slots. The new mode distinguishes rows sharing a single KV base from slots using a table of KV pointers. The matching reduction reads one position and adds the token index. A dynamic position must stay on the device during graph replay.

### What warrants a second pair of eyes

Inspect `a._pad` flags against the multi-slot and SIMT layouts. A grouped fast path is worthwhile only when it can be shown to give identical tile and split behavior. Check numerical invariance at changes in effective split count.

### What should be done in the future

Compare the two corrected generations in the server. Add GPU sanitizer or equivalent bounds checks on the new launch geometry. Measure where preserving row order costs the most.

### Code review instructions

Inspect `git diff 98eb5b4 -- crates/cuda/cu/inkling2_attn.cu crates/cuda/src/runner.rs` at this checkpoint. Compare 11-global-only.txt with 12-per-row.txt for `len=1019 corruption=Some(0)`.

### Technical details

The complete experiment sequence is P04–P08 in reference/02. Shell script 12-rows expects a compiled source overlay named rows. The three base trees repo, probe and rows use the same upstream checkpoint. Test source digest 43c1f2cf0810ebfb33ca75bde8bf6defcbd29d5ba6f4fc928b411f99db238140.

## Step 3: Measure both fixes and validate the driver calls

Release 1017fb0 now passes the two different tests of the emitted prefix. I also verified every original plain one-row continuation before pooling rates. The server test has a much lower rate than the short binary-search fixture.

A deliberate negative test revealed exactly where the toy window moves. While checking that test under the sanitizer I found a separate loader error. Resolving it required a small change to initialization.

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

**Assistant interpretation** — Put the observed speed into context using comparable conditions and continue until the implementation has been tested against the public workloads.

**Inferred user intent** — Produce a result that can stand up to review by the upstream kernel authors.

### What I did

- Rebuilt the two production versions with the release profile. Sequenced the CLI, HTTP and sanitizer runs in tmux. Re-read every timestamp with scripts/21-verify.py. Added P09 to P11.
- Inspected the first memcheck failure with the function attributes and kernel declarations in hand. Removed a superfluous dynamic memory request in crates/cuda/src/runtime.rs and repeated the tests.
- Read the two public protocols and opened GB10-006 to extend the comparison.

### Why

Every acceleration trial needs the original reference to survive. The four launches provide a cost control for the new draft engine. The branch-off fixture checks that the regression test can distinguish the two kernels.

### What worked

Target equality at all six original prefix lengths, 24 successful state cases, 5/5 short greedy tests, and 36/36 response digests. Median 48.27456 plain and 66.77963 DSpark tok/s. For the small fixture, the two sanitizer tools reported zero errors on the final loader.

### What didn't work

The first parser dropped the Rust test's first line. The one-line origin change back to the old layout failed on row 4. Compute Sanitizer stopped on cuFuncSetAttribute before it reached synccheck. All are preserved in P10 and P11.

### What I learned

A single-prompt 107.32 tok/s coexists with 66.78 on a mixed test. The second rate is close to 66.69 in the tuned vLLM DSpark report. The prompts, token budget and clock boundaries matter.

### What was tricky to build

Restricting sanitizer runs to the small fixture allows tight inspection of the exact local-window transition. The loader failed before the relevant kernels ran. An ignored error could have hidden another problem, so I left API error reporting enabled and reran both tools.

### What warrants a second pair of eyes

Check 23-rescan.txt against the new runtime hash. In particular confirm that the other dynamic allocations in weights.rs still opt in. Confirm that the CLI records 25 rounds and the HTTP client excludes warmup from both modes.

### What should be done in the future

Keep this release available to supply a plain reference for all draft and width experiments. GB10-005 owns proposal quality. GB10-006 owns external comparability.

### Code review instructions

Review 98eb5b4 and 1017fb0 in order. Inspect the small loader diff separately. Run python3 scripts/21-verify.py within the ticket. The stable test includes the deliberately failing 15/24 earlier state case.

### Technical details

Release perf_inkling SHA-256 15cf1fef1c0419144d415026133197499f497862d21dfefb813da31d1e91e225. Server 762b6dae40959ff8823766efadf50cf53822334a8f95a850cd690b685bd034c3. Local GB10 device, TP1, context 32768, streaming SSE, three prompt families × three repeats × four launches.

## Step 4: Publish the evidence and preserve a benchmark control

I wrote the report around the 1,019-token counterexample so that a new engineer can work from the state contract to the kernel changes. It includes the negative branches and describes the scope of the tests. The go-go-parc copy and the ticket have the same article body.

### Prompt Context

**User prompt (verbatim)** — See GB10-002, Step 1, including both follow-up instructions.

**Assistant interpretation** — Deliver the deep dive after the numerical checks and keep the investigation reproducible.

**Inferred user intent** — A reader should be able to examine the control that failed and understand exactly how a later optimization might regress it.

### What I did

- Added the technical article, connected the prior report and referenced the source checkpoints and raw fixture.
- Checked the two diagrams using Chromium and Mermaid, verified file links and metadata, and parsed the Markdown with Pandoc.
- Added the optional client argument to 15-serve.sh for GB10-006. Its default remains 14-http.py.

### Why

The exact tests should be repeatable even after the next drafter has replaced the previous experimental executable. A common launch script keeps server settings stable.

### What worked

The vault push advanced 984f1e6 to 7f6a4f5ea13894f05c6dd21728ae773468bfb4d2. The push check returned the identical SHA for remote main. All 2,878 words of the Markdown body matched the ticket. Both rendered diagrams had eight nodes.

### What didn't work

Nothing failed during publication. The fixture limitations and first sanitizer failure remain in P05 and P11.

### What I learned

Observed agreement across multiple generations of code is easier to verify when the original unspecialized executable survives alongside the candidate.

### What was tricky to build

One common client hook supports the second benchmark without changing the first protocol or leaving multiple servers active.

### What warrants a second pair of eyes

Verify each local source URL and the two links to the upstream client and previous vault article. A collaborator on another machine will need the project checkout to resolve local file links.

### What should be done in the future

Use GB10-006 for the longer public benchmark, including counts and digests, and continue GB10-005.

### Code review instructions

Read the report's state diagram alongside 11-state.rs. Recompute scripts/21-verify.txt before reusing the result. No change to the numerical reference is implied by closing the ticket.

### Technical details

Runtime cleanup 5f0628a. Vault Projects/2026/12/13/PROJECT REPORT - GB10-004 - Why two greedy Inkling decoders disagreed on DGX Spark.md. Only this vault note was staged.
