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
