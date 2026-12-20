---
Title: Diary
Ticket: DC-011
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/examples/dense_verify.rs
      Note: Dense verification cost control
    - Path: repo://ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/04-held-out-results.md
      Note: E2 E3 paired decision
    - Path: repo://ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/05-controls.py
      Note: Raw trial checks
    - Path: repo://ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/paired.py
      Note: Paired benchmark collection and reduction
ExternalSources: []
Summary: Experiment design and reproducibility notes.
LastUpdated: 2026-12-19T22:28:39.545023971-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Transfer a public workload and isolate prompt cache bias

Test whether programmable lookahead and expert-aware selection improve committed throughput over the native governor on unseen requests. Separate E2 policy cost from E3 route information.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Verified the upstream question file against its commit and digest. Ran two six-arm HTTP panels against a private Qwen4 DFlash2 server on bling. Saved only identities, decisions, times and counts in the logs. Recomputed the original DC-003 panel separately.

### Why

A prompt set drawn from an established benchmark lets us check workload sensitivity. Changing the checkpoint and the measurement convention makes this an adaptation.

### What worked

The original reduction matched 90 of 90 token sequences. The new first panel completed 234 calls and the primed panel completed 312. All measured HTTP message identities matched their paired ordinary outputs in both panels.

### What didn't work

The first panel gave the built-in DFlash policy 13 full prompt hits versus 26 for the attached baseline. The apparent 10.29% gain disappeared after priming every measured call. Preserved the failed comparison.

### What I learned

The expert variant changed the selected width histogram in 12 of 26 paired calls yet added just 0.13% throughput over confidence. Forward and reverse orders disagreed on the winner.

### What was tricky to build

Switching proposer modes changes prefix eligibility. An immediate same-arm prime isolated this variable for the warm experiment. Replacing the artifact after priming gives independent counters.

### What warrants a second pair of eyes

These are pooled HTTP usage tokens on a shared machine. The benchmark does not record raw token parity, isolated GPU time or p95 callback gaps.

### What should be done in the future

Reserve the remaining independent prompts and reproduce the lookahead and routing ablations in the index. The two-slot mode remains outside E1.

### Code review instructions

Run `python3 scripts/02-reduce.py scripts/pilot.jsonl` and repeat on `scripts/paired.jsonl`. Compare the cache counts before examining performance. The bundled command guide records the download and Spark configuration.

### Technical details

The `01-panel.py` loader checked the published file digest. The repeated invocation used a different private socket, represented in the saved script by `--socket`. Both sessions exited. Only the pre-existing service remained on the GPU.

## Step 2: Specify the benchmark and its negative controls

Compare adaptive scheduling and expert-cost features on matched workloads.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-011 intern guide and deliver it to reMarkable.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I checked both reductions and described the required workload split, action comparators, per-launch expert labels, dense reference and shuffled-feature controls.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

The immediate-prime panel matched cache counts for all 26 pairs. Both reductions reproduce the archived reports. The paired native result is essentially unchanged. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

The first HTTP panel confounded cache state with policy. No measured comparison matched cached counts across every arm.

### What I learned

Compare adaptive scheduling and expert-cost features on matched workloads.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Pin workload and model manifests, separate pilot, tuning and held-out splits and qualify all policies against DC-013.

### What warrants a second pair of eyes

Check that observed expert counts belong to the correct launch and that a future label never enters the decision view.

### What should be done in the future

Qualify all arms on DC-013, then collect held-out data before making E2 or E3 claims.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-evaluating-adaptive-speculation-and-expert-cost.md). Cross-check its worked example against the files in RelatedFiles. Check that observed expert counts belong to the correct launch and that a future label never enters the decision view.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-011 Evaluating adaptive speculation and expert cost.pdf -> /ai/2026/12/19/DC-011
```

## Step 3: Freeze workload identities and select the measurements

The pilot used one first turn per raw Spec-Bench category. I separated those 13 exposed questions from the new tuning and evaluation samples. I also checked the delivery and round events needed to measure useful progress and identify divergent outputs during an HTTP request.

### Prompt Context

**User prompt (verbatim)**

> ok, impement the remaining tickets, use subagents if appropriate, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Implement the DC-011 paired policy and feature ablations, keep evidence in this ticket and coordinate the engine work with the other tickets.

**Inferred user intent** — Test whether flexibility or past expert costs change the measured result, preserving negative evidence.

**Commit (code)** — The implementation starts from `1a46e33`. The parent agent owns the integration commits.

### What I did

- Checked the original driver, pilot reducer and the DC-012 `capture.Operator` and `chat` helpers.
- Retrieved the public file from commit `fd2c1cd7d2201ef71db4c5f4e455008f017967bf`. I checked its digest against the pilot before examining its identifiers.
- Excluded the pilot ID in every category. Order the rest by the digest of their decimal ID. Use the first two for tuning and evaluation respectively, keeping all turns of a question together.

### Why

Choosing questions based on measured speed would make the speed estimates depend on the policy being tested. The digest ordering depends on public IDs alone. The split preserves the existing raw-category mix for comparison with the pilot.

### What worked

Python 3.11.3 read 480 distinct first-turn texts. The largest selected first turn takes 3,050 UTF-8 bytes. The Node compiler probe parsed a width selector from JSON on standard input and returned `select_verify_width`.

### What didn't work

`curl -fsSL 'https://raw.githubusercontent.com/hemingkx/Spec-Bench/fd2c1cd7d2201ef71db4c5f4e455008f017967bf/data/spec_bench/question.jsonl' -o /tmp/dc011-heldout-questions.jsonl && sha256sum /tmp/dc011-heldout-questions.jsonl` failed with `curl: (6) Could not resolve host: raw.githubusercontent.com`. The approved network retry returned SHA-256 `4b6d33e79484f9841c487ee87d1cf6aa8c6066f61d5d482ff09e5a007fafdf04`. Keep only the identifier manifest and measurements in version control.

### What I learned

The delivery clock records server sends. The existing streaming client separately records nonempty text chunks. These events have different populations. The DC-013 physical handoff investigation also found mismatches. These runs therefore supply diagnostic evidence only.

### What was tricky to build

Each revision has a 256-event queue. A request capped at 64 tokens may require up to 64 deliveries, 64 delivered IDs and 63 completed speculative rounds after prefill. Recording these in one revision leaves room for the request boundaries. The per-launch probe and selector can use a separate revision.

### What warrants a second pair of eyes

Independent IDs do not guarantee independent subject matter. Only one held-out question per category fits this first hardware pass. Report the category composition, cache treatment and precision limits explicitly.

### What should be done in the future

Collect matched four- and eight-row labels on both splits. Train only on tuning cases and retain the held-out labels for retrospective evaluation.

### Code review instructions

Compare `01-panel.py` to the frozen IDs. Check that the paired benchmark uses the existing streaming client and the operator's revision and loss counters.

### Technical details

The planned terminal comparison includes callback IDs and message digests, finish reason and token count. Capture timings independently of selector attachment and priming. Use the recorded service clock for callback gaps.

## Step 4: Validate launch histories and fit the selectors

The paired Spark probes completed with identical prompt cache counts. The tuning fit used 235 matched positions from 13 questions. At each position it used both observed histories with the same paired outcome. The offline test recovered a further 220 positions on separate questions. The trained selector had only three different actions in 440 held-out views after adding the preceding expert count.

The live evaluation was started only after freezing the fit and compiled programs. The oracle calculation uses the future footprint at the probe's eight-row launch. Its inputs remain outside the production selector schema.

### Prompt Context

See Step 3 for the implementation request. This step implements the DC-011 policy and analytics portion of that request.

**Commit (code)** — `65568f6` supplies the launch labels and feature fields in the engine. The scripts, diagnostics and frozen artifacts are staged for the integration commit.

### What I did

- Added [paired.py](../scripts/paired.py) with a deterministic workload split, a TypeScript compilation step through the existing parser, an HTTP collector built on `capture.Operator` and `capture.chat`, and revision and delivery checks.
- Added [estimate.py](../scripts/estimate.py) to join launches by prefix, fit a width comparison with and without preceding expert features, and evaluate a trained minimum-confidence rule. The no-route and route arms use identical previous-shape state. The shuffled training arm preserves shape and context strata.
- Saved the schedule, source and artifact hashes, model and tokenizer identities, probe observations, fitted coefficients, and [reproduction protocol](../scripts/03-protocol.md). The two fitted future-information models are evaluated only in held-out replay.
- The Spark operator used `python3 -B paired.py probe --socket private/operator11d.sock`. The local authoring step was `python3 -B ttmp/2026/12/19/DC-011*/scripts/paired.py fit /tmp/dc11-frozen`. A repeat fit into a separate temporary directory produced the same coefficients and program bundle digest.

### Why

The engine already provides revisioned attachments and a verified selector grammar. Compiling directly through the existing parser exposes register and schema disagreements before any server-side run. Recording at the selector and the end of each launch lets the reducer check what information the decision actually saw.

### What worked

- Python 3.11 and NumPy 1.26.4 passed the least-squares, resampling and quantile probes. Node accepted JSON input on standard input for the production compiler.
- All 52 probes fully reused their immediate prompt. Each request had the expected number of sent IDs. All 575 tuning and 560 test launches had the correct predecessor view. First decisions started with empty history.
- The minimum-confidence fit selected 0.529802143573761. The shuffled training fit reassigned 440 of 444 views with history. All 13 held-out questions contributed matched positions.
- Four CPU tests passed. They exercise mismatched delivery/launch records, wrong preceding observations, unequal prefixes, held-out exclusion, interval estimates and divergence retention.

### What didn't work

The fitted previous-footprint feature barely changed decisions. Offline round rates on matched held-out prefixes were 105.77 outputs/s for the no-route estimate, 105.70 for the causal feature and 105.81 for shuffled training. Even a model allowed to read the actual future increment reached only 106.59 outputs/s in this comparison. These estimates omit how a new schedule changes later prefixes and do not establish the service result.

### What I learned

A prefix of at most eight rows cannot assign more than eight rows to any expert. The kernel's distinct and group counts therefore coincide here. The number of additional distinct experts in the second four rows was 228 to 780 across held-out matched positions, averaging 435.06 across all layers per launch. The fit can exploit variation in that number only if it has useful predictors of the next launch.

### What was tricky to build

Fixed width four and fixed width eight can reach the same logical anchor with different histories. The join checks actual delivered IDs through that anchor, the unclipped shapes and the ready menu. Its two observations share one paired outcome. Resample complete questions in HTTP analysis so neither the two feature views nor the mirrored passes inflate the number of independent questions.

### What warrants a second pair of eyes

Check `matched` for off-by-one errors near a terminal stop, control access to the preceding rather than current footprint, and the separate fit for each oracle. The 512-row shuffle stratum follows the service's prefill chunk setting. A previous width of zero denotes the initial decision.

### What should be done in the future

Reduce the complete HTTP evaluation, retain any differences and compare chronology against the raw engine controls. The sequential proposer and draft-tree experiments need a separate backend before they can reproduce the published methods.

### Code review instructions

Run `python3 -B ttmp/2026/12/19/DC-011*/scripts/test_paired.py`. Inspect `fit-programs.json` for every live feature read. Re-run `fit` on copies of `schedule.json`, `probe-manifest.json` and `probes.jsonl` in a clean directory. Compare the regenerated bundle with the recorded source and hashes.

### Technical details

`fit-programs.json` has SHA-256 `e7efcdb2787bc49b8cc54c097ad41541e2377d0bf967b629d977a65ef65b50f7`. The 4/8 tuner used 235 of 240 coincident positions. Five positions had another shape. The held-out join used 220 of 233 coincident positions. Thirteen had another shape. The recorded HTTP client used a distinct private socket to avoid the existing pilot socket path.

## Step 5: Reduce the held-out HTTP comparison

The held-out trial completed all 364 scheduled measurements. The fitted controller without route observations gave the highest pooled HTTP throughput. The estimated gain over native was 4.25%. Adding the previous expert footprint reduced that rate by 1.52%. The writing example also exhibited an 8.90% callback p95 regression under the best aggregate policy.

These results support continued use of the native rule as the reference. The loaded equivalent tracked the same decisions closely enough to measure policy cost in this configuration. The proposal's adaptive and incremental gain targets remain unmet.

### Prompt Context

See Step 3 for the original implementation request and Step 4 for the proposal and training protocol.

**Commit (code)** — `65568f6` supplied the engine and `9bba9a3` froze the workload, measurement code, fitted artifacts and probes. This entry archives the subsequent evaluation and reduction.

### What I did

- Collected the output of `python3 -B paired.py evaluate --socket private/operator11d.sock` from the Spark run. The setting was one Qwen4 DFlash2 slot on GB10 driver 580.178.04 with a 4,096-token context and 512-row prefill chunks.
- Kept [the evaluation manifest](../scripts/evaluate-manifest.json), [every measured request](../scripts/evaluations.jsonl), [the machine-readable reduction](../scripts/report.json) and [the technical findings](../scripts/04-held-out-results.md) with the ticket.
- Compared policy and observer invocation counts, token sequences, output digests, completion lengths, stop reasons and cache hits. Compared ordered width decisions with native and with the selected reference.

### Why

A predictor can change an action and still lose overall when generating its features costs more than it saves. A change in order can be invisible in a width histogram. The full service run captures both kinds of effects. The native and no-route comparisons answer separate questions.

### What worked

All measured calls reported a full cache hit and agreed with their own prime on message identity, length and finish reason. All 14 arms produced the same 1,554 delivered tokens over their 26 measurements. The generated-plan, loaded and emitting equivalent selectors matched every native decision. In the scripts directory, `python3 -B test_paired.py` passed five tests. `python3 -B paired.py report . | diff -u report.json -` reproduced the output exactly.

### What didn't work

The previous footprint changed only six ordered schedules in the 26 measurements and lost HTTP throughput relative to no-route. Training with shuffled features gave a similar loss. The best measured adaptation did not reach the proposed 5% gain. The earlier DC-013 cross-prefill discrepancy still limits qualification. No execution failures or lost records were observed in this HTTP panel.

### What I learned

The no-route rate rose from the native 110.87 to 115.58 HTTP tokens/s. The 95% paired interval for the relative difference was 0.95% to 8.17%. Adding the preceding footprint reduced the rate to 113.83 tokens/s with an interval for the change from −1.90% to −1.16%. The shuffled training arm produced 113.51 tokens/s. Retrospective marginal labels changed more choices than preceding labels yet supplied less than 1% extra replay rate in the fitted model.

### What was tricky to build

Client timings include streamed response handling. Server sends occur before some client chunks and include multiple token sends per speculative burst. Compute callback p95 from adjacent server send timestamps within each request. Exclude the first send and its token from the post-first-send estimate. Keep both orders of every question together throughout bootstrap resampling.

### What warrants a second pair of eyes

The 13 question families are a narrow category sample. The estimated callback tails on individual questions have only two passes per policy. Interpret the observation cost together with the induced shape changes. Equivalent output on these requests cannot settle the independent state-handoff question.

### What should be done in the future

Use the independent engine and dense controls for their respective execution scopes. Qualification of a new state path, sequential lookahead or tree-based expert routing requires its own tests and inputs.

### Code review instructions

Inspect `estimate.py` at `check_invocations`, `matched`, `comparisons` and `reduce`. Check that the two route variants use no-route for their denominator. Recompute the result with the commands in [the technical report](../scripts/04-held-out-results.md).

### Technical details

The 364 timed HTTP intervals sum to 207.44 seconds. Primer calls, attachment changes and drains are outside those windows. The report uses 3,900 family resamples and the frozen seed 42. The SHA-256 of `report.json` is `a02963fe1e645c6977b465921dedc8613c21f9e876ccff2ff2374ee1e31124a6`.

## Step 6: Separate width cost, service time and selection overhead

Added raw greedy and dense controls. Declined E2 and E3 promotion on held-out evidence, corrected score telemetry and preserved positional replay.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-011, preserving enough evidence for independent review.

**Inferred user intent** — Complete the remaining program and research work and keep an auditable record of what was qualified.

**Commit (code)** — 0175caa

### What I did

Built the dense example on the GB10 and ran it on the 13 held-out questions. Used both orders of the two endpoint widths after two priming passes. Added a greedy option and a post-first-callback clock to the existing Qwen4 panel. Rechecked the measured results with `python3 05-controls.py` and the paired report with `python3 -B paired.py report .`.

### Why

Width changes work in dense layers as well as routed ones. A dense verifier is a negative control for the routing explanation. The raw engine panel separates cold-prefix service from post-prefill inference.

### What worked

All 104 dense verification results matched serial continuation. All 26 timed pairs showed a positive width penalty with median 1.2616 ms. The 90 Q4 trials agreed on output. Native and compiled gave 140.36 and 140.03 post-first-callback tokens/s. The fitted held-out HTTP selector reached 115.58 versus 110.87 for native. Its marginal gain from previous expert information was negative.

### What didn't work

The initial private socket name for the dedicated server was occupied by a stale socket. The listener reported address in use, OS error 98. I assigned `private/operator11d.sock` to this run. An attempted extension of the width event made `node --test tools/decoding-compiler/programs.test.mjs` fail at line 39 on the positional schema. I kept the existing event layout. The selector already has the four new fields.

### What I learned

A selector reading only `p_min` enabled draft scores but the observatory originally left its features flag at zero. Sharing one predicate between the CUDA producer and the observer fixes reporting without requiring a new trace format.

### What was tricky to build

The ordinary dense verifier accepts two through four rows. We compare two and four at one prefix and time only the verifier call including synchronization and returned IDs. The reference suffix comes from serial calls. Reusing the verifier avoids adding a new dense drafting implementation.

### What warrants a second pair of eyes

The controls have different denominators, prompt sets and target models. Check intra-panel comparisons only. The fitted no-route control obtains previous width from a state cell and does not pay for the routing kernel.

### What should be done in the future

Keep the native default. Resolve DC-013 before promotion and repeat on another device before generalizing. A sequential draft experiment requires an actual sequential backend.

### Code review instructions

Start with `scripts/04-held-out-results.md` and its exact reproduction commands. Inspect `crates/cuda/examples/dense_verify.rs`, `scripts/05-controls.py` and the minimum-confidence test in `crates/inference-programs/tests/bundles.rs`.

### Technical details

Probe and info reported CUDA sm_121 with 109.52 GiB effective budget and 3.19 GiB dense footprint for context 4096 and one slot. Dense and raw Q4 harness `b85286e`, held-out results `e36bdbd`, telemetry fix `0175caa`. The final Spark release rebuilt successfully. The scoped CPU suites and all archived numerical reductions passed.
