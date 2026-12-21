---
Title: Diary
Ticket: DC-027
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner/rows.rs
      Note: Device and host completion ordering
    - Path: repo://crates/inference-programs/src/probe.rs
      Note: Per-request counter reservation, host details and reconciliation
    - Path: repo://tools/decoding-compiler/workbench/src/probes.ts
      Note: Scoped observations and panel generation
    - Path: repo://ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/05-live.py
      Note: Direct and replay qualification driver
    - Path: repo://ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/08-relay.py
      Note: Browser and offline export fixture
ExternalSources: []
Summary: Investigation and publication history for DC-027.
LastUpdated: 2026-12-20T18:53:59.146487154-05:00
WhatFor: Trace the evidence and open work behind the guide.
WhenToUse: Use to add read-only probes, client instrumentation or exports.
---

# Diary

## Step 1. Follow probe data into the workbench

I traced the current event and result paths, including tool-body streaming, then fed synthetic per-probe results derived from real row counts to the actual Relay reducer. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Assistant interpretation** — Write and deliver the guide for DC-027 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `crates/cuda/src/qwen4_runner/activation.rs` and `crates/inference-programs/src/catalog.rs` with the other sources linked in the guide.
- Ran `node ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/01-relay-merge.mjs`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

A turn-wide histogram must combine only compatible bins and revisions. Replacing the latest-result convention globally would change existing widgets.

### What worked

The two invocations provided 49 and 57 rows. The generic latest-result lookup returned 57. The sum was 106 and both event IDs survived. The three current metrics tests passed. The fixture exercised instruments directly and kept the input synthetic.

### What didn't work

No execution failures in the final ticket experiment. The proposed schema adds a descriptor to the start record. There is no GPU margin capture in this experiment.

### What I learned

Existing Relay events preserve both call IDs. It is the generic result lookup that overwrites the earlier named value.

### What was tricky to build

Live detail and cumulative counts need different reset points. A second empty page must not replay an old detail. A cumulative snapshot must never be added to its predecessor.

### What warrants a second pair of eyes

Inspect the current event and export schema checks, capability of the pinned mode and incomplete-call presentation.

### What should be done in the future

Implement checked probe bindings, per-request device accumulators and bounded transfers at existing fences. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-tracing-gpu-score-distributions-from-cuda-to-relay.md). Inspect [the probe](../scripts/01-relay-merge.mjs) and compare the saved output. An existing baseline check is `cd tools/decoding-compiler/workbench && node test/metrics.test.ts`.

### Technical details

DC-026 provides device reductions. DC-025 defines the workload and clock controls. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-027 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-027 GPU instrumentation in Relay.pdf -> /ai/2026/12/20/DC-027
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Implement checked probe bindings, per-request device accumulators and bounded transfers at existing fences.

## Step 3. Admit the probe and publish invocation-local observations

The initial implementation isolates device totals from host writes and event backpressure. The existing transport can carry these observations. It needed a pinned descriptor on the start and a second copy on the retained result. This checkpoint covers the host and transport. The GPU producer and Relay binding are being qualified separately.

### Prompt Context

**User prompt (verbatim)**

> Implement, and commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After eac ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).
>
> Use subagent if appropriate

**Assistant interpretation** — Implement the DC-027 observation path alongside DC-026, keep evidence in this ticket and prepare the technical report.

**Inferred user intent** — Author, inspect and compare actual GPU measurements inside the existing inference workbench.

### What I did

- Read DC-026 and DC-027 and agreed on `Session::publish_probe(head, details, lost)` and `Session::finish_probe(rows, bins, saturated)`. The checked row plan from `edbcda8` carries the binary64 boundary bits.
- Added the demo `programs/margins.inference`. Running `node tools/decoding-compiler/inference.mjs tools/decoding-compiler/programs/margins.inference` produced counter, map and logits channel declarations. Concatenating the demo and `scripts/03-live.inference` before passing them through the same compiler produced `04-live.json`.
- Changed `Resident::compile`, `Program::instance` and `Output::results`. Updated the stream start and tested all three drains. Confirmed the SDK forwards new fields without a separate parser.
- Wrote `scripts/05-live.py` to exercise a cold observer, switch to a zero factor, switch back, republish, interrupt, reuse, and measure matched greedy pairs with and without detail. The zero factor forces ties without modifying the sampled scores.

### Why

Allocating bins on final readback lets earlier host writes exhaust the 256-bucket limit. Reserving the slots when binding the instance prevents that. The same descriptor accompanies retained results because the existing invocation lookup omits the start record.

### What worked

`cargo test --locked --offline -p inference-programs --lib probe::` passed four tests. The slow-consumer fixture fills the actual queue and causes one host event loss, two injected page omissions and four rejected host statistic writes, while preserving all rows. `cd tools/decoding-compiler && python3 -m unittest test_infer` passed four tests. `cargo +1.90.0 test --locked --offline -p serve --lib logits_pages_drain_on_text_tool_and_silent_completion` passed the text, tool and final-drain test.

### What didn't work

`cargo test --locked --offline -p serve --lib logits_pages_drain_on_text_tool_and_silent_completion` first overlapped the DC-026 module commit and reported `no method named probe found for struct Program`. After restoring the module, the default Rust 1.88 build failed in the existing model crate with `Some errors have detailed explanations: E0133, E0658` during AVX-512 compilation. `rustup toolchain list` showed an installed 1.90.0 toolchain. Using it passed without changes to the model.

### What I learned

The ordered event queue already stores f64 values. No bit conversion is needed for the detail payload. The final counts remain integers throughout the host path.

### What was tricky to build

The device plan has an independent instruction family. The ordinary event verifier looks for host emits, and aggregate discovery looks for Add and Histogram. The catalog now checks the exact device channel, destinations and result types separately and continues to validate every host instruction in the bundle.

### What warrants a second pair of eyes

Review the correlation of page ordinal, completed head and row at the CUDA fence. The event queue has one loss counter for all handlers in an instance. Its losses cannot be attributed to individual channels.

### What should be done in the future

Connect the workbench widgets and run both direct and replay qualification once the GPU code and exclusive benchmark slot are available.

### Code review instructions

Read `crates/inference-programs/src/probe.rs`, then the verifier and result packaging in `catalog.rs`. Repeat the focused Rust tests with Rust 1.90.0. Inspect the compiled demo and the two synthetic margins at equality in the host fixture.

### Technical details

Each probe owns one request-local counter and any declared bins. Finalization checks the bin extent and uses checked integer addition for reconciliation. Detail loss alone does not invalidate a distribution. The driver follows the DC-024 32-output protocol with three AB and three BA repetitions and independent loopback service state.

## Step 4. Aggregate complete distributions in Relay

The generic result binding is still a latest-call lookup. I added a separate grouped reduction that can represent both a complete distribution and a live or interrupted call. Chrome rendered the same bin counts in the inspector, the detached chart and a reopened, offline HTML file. This was a synthetic transport test.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement the Relay measurement and export portions of the ticket using the existing widget and stream code.

**Inferred user intent** — Inspect the measured population and selected details during a turn and preserve the exact meaning when sharing individual panels.

**Commit (code)** — `abb767f` added the host, SDK and HTTP changes in Step 3. `0cc2691` added the DC-026 device producer.

### What I did

- Added the typed descriptor in `src/shared.ts` and per-invocation reduction in `src/probes.ts`. Matching uses the program, exact revision, site and ordered boundaries. Pending and invalid calls remain explicit.
- Connected `instruments` and the inspector. The evaluated-row summary, categorical count chart and detail table are ordinary widget specifications. Each normalized widget retains a caption including its call IDs, units, boundaries and losses.
- Added the bar option to Relay's chart renderer. The existing axis, cursor, normalizer, tile and offline viewer paths handle both line and bar series. A single nonnegative series gives each categorical bin one height from a zero baseline.
- Added `scripts/08-relay.py` and [the synthetic inspector screenshot](../various/02-probe-aggregation.png). Extended `scripts/05-live.py` with native sampled control and observation, then a fused greedy rejection case. Recompiled its fixture.

### Why

When a worker loses one of two details for the second call, the final bin still has two observations. Counting delivered details would recover only one. Filtering out every result with a queue loss would discard all 57 rows in that call.

### What worked

`node test/metrics.test.ts` passed five tests. `pnpm run build` type-checked the client and completed the Vite build with the large-chunk advisory. All 15 workbench tests passed with bubblewrap permitted. Chrome 138.0.7204.168 ran the script against request-intercepted static assets without a server. Pooled bins were 3, 6 and 97, which sum to 106. Selecting call 1 produced 1, 3 and 45 in its exported chart and detached tile. Offline HTML contained neither the synthetic prompt nor the reply. A pointer check returned the exact count 97.

### What didn't work

- `pnpm test` under the outer sandbox failed in `test/workbench.test.ts`. Running `node test/workbench.test.ts` printed `bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted`. The authorized run with bubblewrap's namespace access passed.
- `python3 -B ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/08-relay.py` identified a cursor issue. A repeated hover hit the transparent SVG line, reporting `class="cur" opacity="0" ... intercepts pointer events`. Setting `pointer-events="none"` on the cursor preserved the SVG's pointer listener. After rebuilding, the hover and offline export assertions passed.

### What I learned

The normalized props survive both widget persistence and panel-only export. A caption there works for those paths without embedding raw invocation records in a single-panel artifact.

### What was tricky to build

A distribution can arrive one record before completion. An interrupted stream at this point must retain the received record for inspection while excluding it from completed observations. The reducer requires the terminal record, finalized device counters, safe integer arithmetic and exact agreement between summed bins and evaluated rows.

### What warrants a second pair of eyes

Review the table's invocation IDs when multiple programs use the same channel name, and check the button for exporting a single panel. The chart uses categorical width for every interval including both unbounded end bins.

### What should be done in the future

Validate the generated plan with the hardware qualification script and analyze matched control pairs. Browser fixtures do not measure device latency.

### Code review instructions

From `tools/decoding-compiler/workbench` run `pnpm run build` and `pnpm test`. Run `python3 -B ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/08-relay.py` at the repository root.

### Technical details

The fixture uses the 49- and 57-row counts of Step 1 with synthetic distributions, two visible details and one omitted page detail. The separate unit tests exercise changed boundaries, a new revision, a different event revision, a missing result, saturation, conservation failure and interruption.

## Step 5. Compare graph replay and direct submission on the Spark

The graph and direct workers produced identical token ID sequences, round records, usage, finishes, program pins, selected details and bin counts for 40 completed calls each. Each also rejected one unsupported greedy request and handled one client disconnect. The trial surfaced an important limit of the performance result. The selected counting prompt never crossed the ordinary detail threshold.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Qualify the observer under the same model, prompt and delivery constraints as its control.

**Inferred user intent** — Determine what the observer counts and the actual cost of obtaining those counts.

**Commit (code)** — `19d5f3b` added the Relay panels, browser script and native controls. The Spark runner contained the implementation from `0cc2691` with the DC-026 tests, before the later sampler specialization.

### What I did

- Re-ran Rust 1.90 tests for all 15 inference-program library tests and the five inference HTTP tests. The four SDK tests, Node compiler tests, all 15 workbench tests and the final Chrome fixture passed. Compared the demo plus control deployment against `scripts/04-live.json` byte for byte.
- Coordinated with the DC-026 implementer on a single GPU slot. They built the release binary with `cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local` in the isolated Spark checkout and ran `python3 -B "$s/05-live.py" graph` followed by `direct` in tmux. Their device test suite passed all five cases.
- Collected `scripts/06-graph.jsonl` and `07-direct.jsonl`. Used `09-compare.py` for independent row and delivery reconciliation, and `11-replay.mjs` to apply the real Relay reducer to the saved observations. Each pass groups only records from one engine process.
- Added an all-details variant changing only the predicate threshold from 0.25 to 1e39. This exceeds twice the maximum finite FP32 magnitude. Recompilation matched `scripts/12-all.json` byte for byte.

### Why

A timing result for a stream that publishes no records cannot describe the cost of HTTP event delivery. The all-tie observer verified the data path, but its zero multiplier changes the observer arithmetic. Raising only the threshold makes it possible to measure actual score margins and serialization with the same observation map and bins.

### What worked

The first graph call delivered 32 IDs while counting one projected prefill row plus eight width-four rounds, or 33 rows. Each verification matched three proposals. The output limit reduced the final delivery to three calls. `Margins@2`, `Tie@5`, `Margins@2`, then `Margins@15` demonstrated switching and republication. The first plan took 54,946 µs to compile and 78 µs to load. Both revisits took zero additional compilation and loading time. A one-output call following disconnect reported one row.

The graph HTTP rates for the totals-only pair were 162.21 and 158.84 tokens/s. For the empty-selection detail pair they were 163.73 and 160.45 tokens/s. Median paired worker differences were +4,050 and +4,152.5 µs respectively. The direct empty-selection comparison contained a +15,519 µs worker difference, retained in the observations.

### What didn't work

- `node ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/01-relay-merge.mjs` reported `TypeError: Cannot read properties of undefined (reading 'probes')`. The historical mock had no start record. I supplied the actual descriptor and result envelope in the fixture and added assertions for the new pooled count. Its original text output still matches `02-results.txt`.
- The expected native greedy failure produced `generation did not finish` at the client. The worker-side command `grep -H -F "logits probe requires materialized target scores" graph.log direct.log` confirmed the actual diagnostic in both runs.

```text
graph.log:lunatic: generation failed: logits probe requires materialized target scores
direct.log:lunatic: generation failed: logits probe requires materialized target scores
```

### What I learned

Nine completed heads corresponded to 33 rows and 32 outputs. Replaying the saved logs through Relay gave 99 rows for the original margin program, 298 for its replacement, 231 for the totals-only program and 42 for the all-tie program. All 42 tied rows generated ordered events, with no loss counter increments.

### What was tricky to build

The direct and replay experiments have separate workers with independent revision spaces. The pairing verifies equal pins only within the same deployment schedule. A later run can assign the same numeric revision to a program with different operands.

### What warrants a second pair of eyes

The `run_us` clock includes generation and request finalization. HTTP consumption includes arrival of all records at the client. The difference between clocks is not a direct measurement of the cost of a particular kernel or copy.

### What should be done in the future

Run both all-details arms, replay their observations and publish the measured limits of the experiment.

### Code review instructions

Start at `scripts/05-live.py` and inspect the recorded first and last rounds in `06-graph.jsonl`. Run `scripts/09-compare.py` and `scripts/11-replay.mjs` with the Python and Node commands in the ticket index.

### Technical details

Each comparison uses a fresh control with the same unchanged-temperature hook and width trace. Both arms are primed. Six 32-token pairs alternate AB and BA. The rate is the total number of delivered IDs divided by total time on the stated clock. The median difference is calculated within matched pairs.

## Step 6. Qualify full detail delivery and reproduce the workbench counts

The all-details driver selected every evaluated row using the original scores. Both workers sent all 231 details from seven observed calls. Including the previous experiment, graph and direct execution agreed on 54 completed pairs. These measurements establish the cost of the probe on this particular repeated request.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Validate the end-to-end cost of actually sending measurements, preserve raw evidence and prepare the Obsidian report.

**Inferred user intent** — Decide whether an operator can inspect every projection during interactive inference and identify the expected cost.

### What I did

- Coordinated a second isolated Spark window for the same binary. The runner used `python3 -B "$s/05-live.py" graph --all-details` and then `direct --all-details` with the deployment in `12-all.json`. The initial acquisition used the earlier default driver in `19d5f3b`. The updated driver shares the timing loop between deployments.
- Saved the 14 new records for each policy as `13-all-graph.jsonl` and `14-all-direct.jsonl`. Reconciled every report using `python3 -B "$s/09-compare.py"` and `node "$s/11-replay.mjs"`. Re-running the reducers and comparing against `10-comparison.txt` and `15-replayed.txt` produced no differences.
- Wrote the project report “Observing target score margins from CUDA to Relay” with a four-row hand calculation, real worker records, a screenshot from the synthetic browser fixture and the complete matched timing table. Corrected the wording about the shared HTTP stream and distinguished the example's chosen boundaries from the observed score range.

### Why

A zero multiplier forces synthetic ties. A high finite predicate preserves the real measurements. The threshold 1e39 is larger than twice the greatest finite binary32 score, so every supported difference qualifies.

### What worked

In the first observed graph request, the first gap was 6.9044. The minimum, median and maximum across all 33 positions were 6.4155, 13.1960 and 16.6190. Graph HTTP throughput with all details changed from 161.55 to 158.11 tokens/s, a decrease of 2.13%. Direct HTTP throughput changed from 158.99 to 155.91 tokens/s, a decrease of 1.94%. The medians of paired worker duration increases were 3,993.5 µs and 4,304.5 µs respectively.

### What didn't work

No further qualification failures. The original low threshold remained uninformative on this workload, which is why the additional acquisition is included and reported separately.

### What I learned

The full all-details replay recovers 231 margins per policy and places all of them in the highest bin. In contrast, the zero multiplier emits 42 tied margins per policy across three different request lengths. Each acquisition starts a fresh catalog and may assign the same program revision number to different source text.

### What was tricky to build

A separate high-threshold deployment must retain the control, sampling policy and trace configuration. I regenerated the deployment from the public program by changing only the predicate. I checked that the binary64 threshold reconstructed from its two words had the intended value. Both histogram-edge comparisons are recomputed from the returned details in the all-details driver.

### What warrants a second pair of eyes

The two service clocks include much more than the reduction. Six comparisons on a single counting prompt do not estimate effectiveness across a dialogue workload. Review the retained direct outlier before comparing pooled rates with medians.

### What should be done in the future

A separate experiment could label each projected row with acceptance or rejection to study the delivered population. The current executable contract deliberately reports all evaluated rows.

### Code review instructions

Use the commands in the ticket index. Compare `10-comparison.txt` with the original records and inspect the histogram and invocation counts in `15-replayed.txt`. The reproducible browser script and the real observation replay test different boundaries of the system.

### Technical details

Each all-detail worker ran one control warm-up, one observer warm-up and six alternating control/observer pairs. The warm-up is counted in the delivery reconciliation but excluded from the timing table. Graph and direct exposures are compared independently for each deployment.

## Step 7. Publish the report and close DC-027

The [technical report](https://github.com/go-go-golems/go-go-parc/blob/b0c02e17d2d6a1295304b846fef6eec1b5060fdc/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-027%20-%20Observing%20target%20score%20margins%20from%20CUDA%20to%20Relay.md) and the synthetic browser figure are included in vault commit `b0c02e17d2d6a1295304b846fef6eec1b5060fdc`. The publishing agent confirmed the remote main branch. The local copies matched the prepared text and figure byte for byte.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Publish the detailed technical account and retain the exact evidence in the ticket.

**Inferred user intent** — Make the implementation and measurements independently reviewable.

### Evidence and commits

The report references implementation commits `abb767f`, `0cc2691` and `19d5f3b`. The raw measurement files contain 112 records in four acquisitions. Of those, 108 are completed invocations paired by execution policy. Both policies also recorded one disconnect and one rejected request. The close receipt is `.docmgr-operations/close-ea59be9a23340cca31301c3dd59c1cbb.json`.

### Noteworthy decisions or failures

`docmgr doctor --root "$PWD/ttmp/2026/12/20" --ticket DC-027 --stale-after 30 --fail-on warning` reported `doctor checked zero documents for ticket "DC-027"`. With the repository documentation root, `docmgr doctor --root "$PWD/ttmp" --ticket DC-027 --stale-after 30 --fail-on warning` passed. The three saved reduction outputs reproduced byte for byte.

### Remaining requirements and next action

All five tasks are checked. No DC-027 implementation work remains. The report distinguishes the single-prompt observer cost from the broader DC-025 evaluation.
