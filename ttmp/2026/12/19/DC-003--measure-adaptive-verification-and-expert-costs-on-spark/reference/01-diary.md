---
Title: Diary
Ticket: DC-003
Status: active
Topics:
    - inference
    - cuda
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-19T19:57:53.043217523-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## 2026-12-19 — Initial evidence

On the two archived evaluation groups confidence alone projected +3.90% and +3.93% over recent acceptance. Fitting separate thresholds on either side of the native 2.15 threshold gave +3.83% and +3.78%. Start with the simpler policy. No live speedup has been measured.

## Step 1: Turn historical route traces into a pre-dispatch score

I fitted the recorded work from GB10-028 using a feature visible before dispatch. The coefficient estimates how extra repeated token IDs change expert use at fixed width. It is not a prediction based on looking up the actual future routes.

### Prompt Context

**User prompt (verbatim):** See DC-001, reference/01-diary.md, Step 1.

**Assistant interpretation:** Compare recent acceptance, draft confidence, and the added value of predicting expert work.

**Inferred user intent:** Retain target behavior and measure the entire cost of the decision on live requests.

**Commit (code):** d7caf05 — DC-003 Compare native, generated, confidence and route-aware policies with warmed draft state.

### What I did

- Used GB10-041 cutoff 1.6287028789520264. Recomputed the original groups using 00-model.py. Regressed layer-mean distinct experts and eight-row work groups on repeated IDs after centering by width. Bound a mapped seven-float confidence buffer at the initial and captured proposal calls.

### Why

- The repeat feature can be computed directly from eight ready IDs. A real router output would already require running the forward pass. The single-slope model shares evidence across widths instead of fitting a 12-row slope on one observation.

### What worked

- 566 historical blocks with 40 layers each. Distinct-ID and group slopes were -2.20164 and -2.09036. Node checked 363 extended vectors and replayed 111 decisions. `cargo test --locked --offline -p cuda --lib --test kernels_smoke` passed including 16 smoke tests. All three adaptive arms passed 192 forced cases each on GB10.

### What didn't work

- Historical split thresholds did slightly worse on the two held-out groups (+3.83% and +3.78% against recent acceptance versus +3.90% and +3.93% for one threshold). Kept the single threshold.

### What I learned

- The measured counts agree at widths four and eight by construction. The common slope is influenced by the 215 width-sixteen rows. A change in the historical prompt mix could alter it.

### What was tricky to build

- CUDA graphs capture the confidence pointer. Reusing a graph captured without it would leave stale scores. Allocate one stable buffer for the runner and include pointer presence in the graph key.

### What warrants a second pair of eyes

- Check for identical decisions by the two cost models. Any observed difference in time between identical schedules may be ordinary timing variability.

### What should be done in the future

- Compare end-to-end rates, p95 delivery intervals and host control time per round.

### Code review instructions

- Trace the generated threshold back through compile.mjs and the host adaptive function. Rebuild routes.json using 00-fit.py. Run the DC-001 accounting check on each policy section of dc3-qual.log.

### Technical details

- For each new position from index four through seven, count whether the ID already occurs in an earlier row. Divide confidence by one plus the normalized slope times the centered count. The generator checks positive relative cost at both endpoints.

## Step 2: Reject an apparent 17% improvement in the pilot

All pilot outputs agreed, yet the first prose comparison used different width sequences. This invalidated the comparison as an estimate of compilation overhead. I retained the pilot in dc3-panel.log, changed the warmup design and added an equality check on the actual execution sequence.

### Prompt Context

**User prompt (verbatim):** See DC-001, reference/01-diary.md, Step 1.

**Assistant interpretation:** Qualify the comparison before drawing performance conclusions.

**Inferred user intent:** Prevent order and initial device state from determining the apparent winner.

**Commit (code):** d7caf05 — corrected workload protocol.

### What I did

- Ran `target/release/perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-policies --iters 128` with an unrelated 24-token warmup, forward and reverse orders. Compared native against compiled by prompt and direction.

### Why

- The two arms implement the same rule and should see the same inputs. Inspecting token IDs alone would miss different amounts of work.

### What worked

- All 70 requests agreed on target IDs. The original model found 113.115 tok/s for native and 132.904 for compiled. The discrepancy was a diagnostic, not an adoption result.

### What didn't work

- `python3 02-report.py dc3-panel.log` stopped at `assert decisions['native']==decisions['compiled']` with `AssertionError` on the forward prose trial. The current reducer labels this pilot explicitly. Native took 53 rounds and compiled 51. Reverse took 51 for both.

### What I learned

- Qwen4DFlash2::reset clears attention rings but retains the dynamic shortlist. This is a plausible source of different drafts, not an isolated causal finding.

### What was tricky to build

- Changing the arm order alone did not give the first drafter the same workload history. Warm all arms with the exact prompt, reset prompt state for each request and check both baseline schedules across directions.

### What warrants a second pair of eyes

- Warm repetition measures a specific workload. It cannot establish cold performance or generalization to novel draft vocabulary.

### What should be done in the future

- Keep the pilot separate. Report only the controlled measured passes for adoption.

### Code review instructions

- Compare dc3-panel.log and dc3-warm.log with 02-report.py. Inspect reset and note_tokens_async in qwen4_dflash2.rs.

### Technical details

- Time includes prefill, draft confidence collection, control and sink callbacks. Initialization, explicit reset and final JSON serialization are outside the timer.

## Step 3: Measure warm controlled requests and decide on deployment

I repeated the comparison with prompt-specific warmup for each arm, checked every output ID and rejected inconsistent native schedules. The aggregate confidence gain fell below the adoption criterion. Leave production dispatch unchanged.

### Prompt Context

**User prompt (verbatim):** See DC-001, reference/01-diary.md, Step 1.

**Assistant interpretation:** Finish the live comparison and state a recommendation.

**Inferred user intent:** Distinguish a useful implementation from a justified change of defaults.

**Commit (code):** d7caf05 — DC-003 Compare native, generated, confidence and route-aware policies with warmed draft state.

### What I did

- The same panel command as Step 2 ran in tmux dc3-warm, with 30 warmup and 60 measured requests. Measured each prompt in forward and reverse order. Replayed `bash ttmp/2026/12/19/DC-003*/scripts/01-reproduce.sh` to refit coefficients, verify generated code and reduce traces.

### Why

- Elapsed time includes the model call and all collection in it. Aggregate delivered tokens over aggregate elapsed time. Use nearest-rank p95 across consecutive callback gaps after the first token. Exclude warmup. Retain the full arm orders.

### What worked

- 90/90 target ID sequences matched. Native and compiled chose the same widths on every measured pair. Native 134.775, compiled 134.495 and confidence 137.827 tokens/s. Both cost variants chose identical schedules, giving 137.758 and 137.775. All 20 host and smoke tests passed, both CTK modes passed, and the archived fit reproduced FP32 parameters.

### What didn't work

- No additional validation failures. Neither the planned 5% overall gain nor 3% incremental route gain was observed. The pilot remains explicitly labeled in 02-report.py.

### What I learned

- Code improved by 6.04%, but records used 16 rows throughout and prose improved only 0.32%. Identical aggregate width counts can hide different per-prompt choices.

### What was tricky to build

- The CPU control clock starts before draft inspection. GPU confidence work belongs to overall time. Treating the host clock as the full cost would misstate the economics.

### What warrants a second pair of eyes

- These are repeated prompts with one seed on one shared GPU. A pair in each order is enough to expose order sensitivity but cannot establish a population confidence bound.

### What should be done in the future

- Retain native selection. A larger independent workload with cold vocabulary isolation would be needed before recommending a default.

### Code review instructions

- Start with scripts/summary.txt, 02-report.py and rounds::panel. Check the two raw logs independently. Machine load was sampled at boundaries and Qwen4 DFlash2 stayed resident.

### Technical details

- All measured requests reached the 128-output benchmark limit. Token gaps include near-simultaneous deliveries within a block. The service at port 18672 still returned q4 and was the only GPU compute process after the study.
