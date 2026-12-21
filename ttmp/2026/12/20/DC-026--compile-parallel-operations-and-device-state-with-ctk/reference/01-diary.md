---
Title: Diary
Ticket: DC-026
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/src/rows.rs
      Note: Shape and effect validation
    - Path: repo://tools/decoding-compiler/rows.mjs
      Note: Read-only expression and device state parser
ExternalSources: []
Summary: Investigation and publication history for DC-026.
LastUpdated: 2026-12-20T18:53:58.278884645-05:00
WhatFor: Trace the evidence and open work behind the guide.
WhenToUse: Use when extending the typed device language or graph owner.
---

# Diary

## Step 1. Lower a partitioned reduction through the pinned toolkit

I traced the existing logit map through CTK, admission and CUDA graph ownership. A new descriptor experiment exercises the CTK interfaces without changing the installed language. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Assistant interpretation** — Write and deliver the guide for DC-026 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `tools/decoding-compiler/logit.mjs` and `tools/decoding-compiler/inference.mjs` with the other sources linked in the guide.
- Ran `node ttmp/2026/12/20/DC-026--compile-parallel-operations-and-device-state-with-ctk/scripts/01-reduction.mjs`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

A pure producer can be fused into the consumer load. A per-row state update requires an explicit order and a separate lifetime from the compiled module.

### What worked

The builder emitted a multiplier of 0.5 and best2. All 12 partition tests agreed with sorting. The smallest two winning IDs were 6 and 13, including at 248,320 columns. The compiler test file passed and all four mode-graph host tests passed. The experiment used the toolkit at 77ed3c7.

### What didn't work

No execution failures in the final ticket experiment. The descriptor is an authoring experiment. The device-side reduction, fold and memory checks are proposed work.

### What I learned

Selecting two distinct IDs under a total order admits an exact partition test. The same argument would not establish floating-point summation equivalence.

### What was tricky to build

The tied input forces comparisons by both score and ID. The design separates the per-invocation zeroing of counters from graph replay.

### What warrants a second pair of eyes

Review the read-only versus destructive stage contract and the number of counters that can be admitted before allocation.

### What should be done in the future

Extend CTK row semantics, frontend specialization and independent admission with checked shapes and effects. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-designing-parallel-inference-programs-with-ctk-and-cuda.md). Inspect [the probe](../scripts/01-reduction.mjs) and compare the saved output. An existing baseline check is `cargo test --offline --locked -p cuda --lib mode_graphs::tests`.

### Technical details

DC-025 supplies performance controls. Start the compiler work with the DC-024 fixture. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-026 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-026 Parallel CTK programs.pdf -> /ai/2026/12/20/DC-026
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Extend CTK row semantics, frontend specialization and independent admission with checked shapes and effects.

## Step 3. Lower a row, a pair and a margin into checked effects

I implemented the typed syntax in the DC-026 and DC-027 examples. A program can map a read-only row, select a pair, compute their margin and update one count and an optional distribution. The code that owns the model verifies these shape transitions and destinations independently. This checkpoint stops at admission.

### Prompt Context

**User prompt (verbatim)**

> Implement, and commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After eac ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).
>
> Use subagent if appropriate

**Assistant interpretation** — Implement DC-026, coordinate with DC-027 on the boundary to request statistics, then measure and publish the evidence.

**Inferred user intent** — Exercise actual GPU operations on the inference path and distinguish the overhead of measurement from changes in model behavior.

**Commit (code)** — `edbcda8` — DC-026 Lower typed score rows and independently verify device plans

### What I did

- Repeated `node ttmp/2026/12/20/DC-026*/scripts/01-reduction.mjs`. The lowering returned the two proposed instructions and the partition check passed all 12 cases.
- Reused the pointwise grammar in `logit.mjs` to parse scalar maps and read-only row expressions. The new parser in `rows.mjs` handles device state, pair and margin bindings, histogram observation and the optional thresholded event.
- Extended the same CTK module with typed stages and effect destinations. Each specialized handler emits a version-one instruction stream. The engine accepts an ordered subset of the instruction enum and verifies the declared destinations before creating a `RowPlan`. Global registry attachment is rejected because it shares statistics between requests.
- Added `programs/rows.inference`, the `tests/rows.json` wire fixture, compiler and Rust negative tests. Agreed on event fields and the publication interface with DC-027.

### Why

A separate row expression parser for clamps and multipliers would duplicate operand checking and rounding. The shared parser binds the field name to the handler and keeps the same operand representation. A two-word boundary preserves a binary64 value through JavaScript JSON, whose integer numbers cannot represent all 64-bit patterns exactly.

### What worked

- `node tools/decoding-compiler/inference.test.mjs` passed 13 tests, including byte identity for the DC-024 scalar fixture and distinct positive and negative zero parameters.
- `cargo test --offline --locked -p inference-programs --lib rows::tests` passed both row tests with DC-027 host edits in the working tree.
- The DataView probe `node -e 'const v=new DataView(new ArrayBuffer(8));v.setFloat64(0,0.25);console.log(v.getUint32(0),v.getUint32(4))'` returned `1070596096 0`, the high and low words used in the event fixture.

### What didn't work

An isolated operation probe using `node --input-type=module` tried `s.op('aCount',{args:1,attrs:{name:'str'}})` on a fresh CTK IR. CTK reported `TypeError: op aCount: attr 'name' would hide the value member 'name'`. Renaming the attribute to `dest` and passing `v.dest` to the target builder produced `[ 'n' ]`. The implementation uses that attribute. No failed production test remained.

### What I learned

CTK can extend an existing lowering after the scalar operations are registered. The deployment can describe a fixed sequence of typed operations without adding host registers for row-valued operands.

### What was tricky to build

The first source example counts the row between binding the pair and observing its margin. The lowered program orders the pure margin before all effects, so both forms have the same verifier. The declared state at the front of the handler is checked against every terminal write. The counter, upper open interval and all interior boundaries together consume the existing 256-bucket budget.

### What warrants a second pair of eyes

Check destination and event schema validation across the admission and catalog layers. A host map must never gain a second writer to device-owned counters. The server must reject a greedy mode lacking materialized FP32 scores.

### What should be done in the future

Generate the reduction and ordered fold. Bind and clear request storage outside captured graphs, then measure on the GPU before drawing performance conclusions.

### Code review instructions

Start with `tools/decoding-compiler/programs/rows.inference`. Run the compiler and compare its JSON with `crates/inference-programs/tests/rows.json`. Follow `parseRows`, `lowerChain`, `File::check` and `RowPlan::check`, then look at the malformed descriptors in `rows.rs`.

### Technical details

The checked order is state declaration, zero or more pointwise operations, top two, margin, count, optional histogram and optional detail. The source parser checks the complete row and scalar expression forms before building CTK operations. The worker rechecks the actual instructions. A separate language extension would be required for general expressions over multiple independent rows.

## Step 4. Generate the reduction and separate graph lifetime from counter lifetime

I connected the row plan to a materialized Qwen4 HF projection. The observation runs before any dense transform or sampled token edits. A first kernel selects two candidates per row. A following single-thread kernel consumes the summaries in row order. The graph and functions remain resident, while each generation receives its own logical counter state.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement device execution, control its lifetime and qualify it on the Spark.

**Inferred user intent** — Make it possible to run an observational program on real target scores while preserving the model's chosen output.

**Commit (code)** — `0cc2691` — DC-026 Fuse read-only score maps with top-two reduction and fold bounded state per head

### What I did

- Factored `emit_ops` and `compile_module` out of the existing pointwise implementation. Only verified operands enter the generated source. The new headerless CUDA template in `crates/cuda/src/logit_jit/rows.rs` defines two entry points in one module.
- Added ABI checks for `RowArgs` in `params.rs`. The launch reuses the projection size check and validates the row extent against `MAX_VERIFY_W`. The implementation writes fixed-width summaries, bounded counters and one page of selected details.
- Changed `mode_graphs.rs` to cache the checked observation together with any destructive map. Runner storage lives longer than all captured graphs. Only a materialized head can activate the probe. The ordinary fused greedy path cannot supply a score buffer.
- Constructed a private source tree at `/home/manuel/data/lunatic-spark/dc026-build` on bling from `edbcda8` with the checked DC-027 host files and the DC-026 runner patch. The tree excludes concurrent DC-028 sampling changes. Builds run in tmux sessions `dc026-build`, `dc026-runner`, `dc026-test-build` and `dc026-nvrtc`.

### Why

Summing state inside each producing block would require cross-block synchronization or concurrent atomic updates. The fold has at most 16 rows to process. Stream order already separates it from all producing blocks. Consecutive launches share the same fixed addresses, so resetting outside capture preserves totals across replay without recompiling functions.

### What worked

- `cargo test --offline --locked -p cuda --lib mode_graphs::tests` passed all five tests, including alternating row maps, changed histogram and event layout, and a repeated specialization under another revision.
- The Spark reported cargo 1.100.0 and CUDA 13.0. A compile-only probe using `/usr/local/cuda/bin/nvcc -arch=sm_121 -x cu -cubin -o test-double.cubin -` accepted `__longlong_as_double(0x3fd0000000000000ULL)`.
- `cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local` finished successfully. The release unit test for the generated constants passed.
- `cargo test --offline --locked --release -p cuda --features cuda --lib logit_jit::rows::tests::gb10_compile_without_device -- --ignored --nocapture` produced 21,176 bytes for the minimum plan and 20,976 for the 254-boundary plan with detail. This exercised NVRTC code generation without a CUDA context while DC-025 owned the device.

### What didn't work

No failed build or compilation checks in this step. A cubin only establishes code generation. Correctness, guard preservation, timing and end-to-end generation still require actual launches.

### What I learned

The first projection, ordinary decode and speculative verification wait in different functions. Joining the page to the invocation immediately after each existing wait covers native stochastic and programmed heads. Joining inside a capture would count compilation activity and miss subsequent replays.

### What was tricky to build

A runner can retain a row kernel after the last request. The explicit activity flag prevents an independent call to the sampling helper from using stale probe storage. A preallocated host page receives a same-stream copy only when the program requests detail. A per-head count of zero explicitly overwrites the previous page length. Finalization waits for outstanding device work before deactivating storage for reuse.

### What warrants a second pair of eyes

Review all fences, the order of graph and buffer destruction, and the counter reset at binding. Verify that the greedy compatibility check happens before enabling the observer. A graph using a retired function or an old pointer can produce plausible stale data even when the score calculation is correct.

### What should be done in the future

Compare direct and replayed summaries to a sorted reference, then run the DC-027 compatibility and cancellation driver. Measure the time for a fused map and reduction against a separate map and reduction on identical inputs.

### Code review instructions

Start at `Qwen4Cuda::bind_execution`, follow `bind_rows`, `launch_rows`, `completed_rows` and `finish_rows` in `qwen4_runner/rows.rs`. Inspect the memory offsets in `params.rs` and the two generated functions in `logit_jit/rows.rs`.

### Technical details

Each page has a 64-bit length and at most 16 pairs of a 64-bit row ordinal and binary64 margin. Each summary has an eight-byte margin and two 32-bit IDs. The counter allocation includes the 256 approved statistic slots and a saturation word. Physical storage uses 256 + 2,056 + 264 bytes on the device and 264 pinned host bytes. The generated reduction block uses 256 threads, matching the existing row sampler and baseline partition experiment.

## Step 5. Separate storage capacity from ordinary graph widths

Review caught an error in Step 4's storage calculations. The common graph menu ends at width 16, but the runner allocates up to 32 rows. The generated code and memory bounds already use the correct constant. The qualification now exercises both the largest specialized graph width and the full allocation limit.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Verify all boundary cases against the current implementation before publishing measurements.

**Inferred user intent** — Establish credible bounds on memory use, measurement correctness and costs.

**Commit (code)** — `159e9b4` — DC-026 Check row results against sorting and compare fused and separate passes

### What I did

I added a GPU test using the full counter budget, a margin exactly on the last boundary, preloaded maximum integer values and another invocation after resetting the storage. I also split width 16 from `MAX_VERIFY_W` in both Rust device tests and the measurement script.

### Why

The ordinary dispatcher captures widths 4, 8, 12 and 16. The common storage contract in `crates/cuda/src/host.rs` defines `MAX_VERIFY_W` as 32. Using the constant as a substitute for the final graph width left 16 untested.

### What worked

The DC-027 contributor called out the mismatch in the draft report. `rg -n 'MAX_VERIFY_W' crates/cuda/src/host.rs` confirmed the value 32. The draft now distinguishes the ordinary graph menu from the additional synthetic width.

### What didn't work

Step 4 incorrectly treated the last graph width as the physical limit. A comment on `try_extend` in `qwen4_runner.rs` still cited 16. That assumption understated the size of the summary and detail buffers. The allocations themselves always derive from the constant.

### What I learned

Inspect the declaration behind storage bounds independently of the menus that select work. Direct kernel tests can exercise a larger row count than the ordinary graph dispatcher chooses.

### What was tricky to build

The last possible histogram bin occupies word 256 of a 257-word allocation. State word zero counts rows and word one records saturation. A boundary-equality input exercises the upper bin. A second request checks that both the last bin and the saturation word reset.

### What warrants a second pair of eyes

Check that synthetic width 32 is labelled separately from the production graph selection menu, including in any timing table.

### What should be done in the future

Run the isolated GPU tests and the model qualification after the DC-025 benchmark releases the device.

### Code review instructions

Inspect `gb10_last_counter_saturation_and_reset`, then compare the loop bounds in both device checks with `MAX_VERIFY_W` and `run_df2_round`.

### Technical details

The corrected actual sizes are 512 bytes of summaries, 2,056 bytes of counters and saturation, and 520 bytes for a detail page, plus a 520-byte pinned host page. The maximum device payload is 3,088 bytes. Per-head transfer copies only the active extent when the event is enabled.

### Build provenance check

Before using the GPU I checked the runner, CUDA template, parameter and cache code, admission, catalog and stream implementation against the recorded commit. The first command used `for path in ...; do git show "0cc2691:$path" | sha256sum | sed "s|  -$|  $path|"; done`. Zsh assigns special meaning to `path`, so the isolated shell reported `zsh:1: command not found: git`, `zsh:1: command not found: sha256sum` and `zsh:1: command not found: sed`. Using `srcfile` as the loop variable restored command lookup.

The corrected comparison reported `crates/cuda/src/logit_jit/rows.rs: FAILED` and `crates/cuda/src/mode_graphs.rs: FAILED`. The first file now contains the test module introduced in `159e9b4`. The private tree had also been copied before adding the final cache test. I applied `git archive 159e9b4 crates/cuda/src/logit_jit/rows.rs crates/cuda/src/mode_graphs.rs` to that tree and rebuilt the binary and tests in tmux session `dc026-provenance`. The release build succeeded. The emission test passed and four opt-in tests remained intentionally excluded before GPU handoff.

The following comparison then returned `OK` for all eleven files. Test bodies are stored separately in `logit_jit/rows/tests.rs`.

```sh
for srcfile in crates/cuda/src/qwen4_runner.rs crates/cuda/src/qwen4_runner/rows.rs crates/cuda/src/logit_jit.rs crates/cuda/src/logit_jit/rows.rs crates/cuda/src/params.rs crates/cuda/src/mode_graphs.rs crates/inference-programs/src/lib.rs crates/inference-programs/src/rows.rs crates/inference-programs/src/probe.rs crates/inference-programs/src/catalog.rs crates/serve/src/http/inference.rs; do
    ref=0cc2691
    if test "$srcfile" = crates/cuda/src/logit_jit/rows.rs; then ref=159e9b4; fi
    git show "$ref:$srcfile" | sha256sum | sed "s|  -$|  $srcfile|"
done | ssh bling 'cd /home/manuel/data/lunatic-spark/dc026-build && sha256sum --check -'
```

## Step 6. Qualify direct and replayed execution on the DGX Spark

All five Rust device tests passed. Both model-service runs completed their checks. The reduction matched an independently sorted reference and preserved every inspected score word. Fusion had a width-dependent cost. The counting workload showed a small throughput loss when the observer was active.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Measure the isolated CUDA operation and compare equivalent live inference workloads.

**Inferred user intent** — Distinguish the capability to inspect real scores from a throughput improvement and retain evidence that permits independent comparison.

**Commit (code)** — `3b1ffd7` — DC-026 Exercise the full row capacity and last histogram slot

### What I did

- After DC-025 released its benchmark slot, I ran `bash ttmp/2026/12/20/DC-026*/scripts/03-device.sh` in tmux session `dc026-qualification` in the private Spark tree. The script executes the opt-in CUDA release tests with one test thread. Saved [the device output](../scripts/04-device.txt) beginning at the test harness header. The ticket's [analyzer](../scripts/05-intervals.py) recomputes each median and paired range.
- Ran the DC-027 model driver serially as `python3 -B ttmp/2026/12/20/DC-027*/scripts/05-live.py graph` and `python3 -B ttmp/2026/12/20/DC-027*/scripts/05-live.py direct`. Both processes used loopback port 18827 and terminated their own server. Collected the records as `06-graph.jsonl` and `07-direct.jsonl` in that ticket. I released the GPU to DC-029 after both runs.
- Compared emitted IDs, details, termination, round history, usage and results across the two policies. Checked the published service summary with `python3 -B ttmp/2026/12/20/DC-027*/scripts/09-compare.py`.
- Wrote a textbook-style report, checked its worked row example, measured intervals, storage arithmetic and reproduction commands against source, and provided it for the go-go-parc vault as `PROJECT REPORT - DC-026 - Compiling read-only score reductions for Qwen4.md`.

### Why

A controlled private scratch experiment tests whether eliminating the separate multiplier changes the cost of the same measured operation. Service qualification compares an observation against the same materialized projection and sampling logic. A different head, output length or acceptance history could make a faster result unrelated to the observer.

### What worked

- The independent sort matched 4,380 summaries, including both winning IDs and the widened margin. The score and guard comparison matched 218,203,560 words. The final counter saturated, then restarted exactly after reset.
- The device timing test alternated fused and separate passes for 31 recorded pairs per shape after excluding warm-up. Both arms produced identical IDs and margins. The table reports the median of separate minus fused device time in microseconds.

| Rows | Direct | Graph replay |
|---:|---:|---:|
| 1 | 1.856 | 0.032 |
| 4 | 5.504 | 4.896 |
| 8 | 10.528 | 8.480 |
| 12 | −89.056 | −90.112 |
| 16 | −182.624 | −184.608 |
| 32, synthetic capacity | 200.832 | 198.976 |

- Graph and direct each completed 40 calls plus one intentionally unsupported head and one deliberate disconnect. The identity observer counted 33 evaluated rows over nine heads and zero margins below 0.25. The zero multiplier produced 33 ties and 33 details with the same delivered IDs. Returning to the original observer and republishing it required no further compilation or capture. The first request after deliberate cancellation counted exactly one row.
- The graph histogram arm had six alternating pairs with a cached 43-token prompt and 32 delivered tokens. Aggregate server throughput fell from 163.64 to 160.26 tokens/s. The extra paired server time had a median of 4,050 µs and final counter readback had a median of 11.5 µs.

### What didn't work

`python3 -B ttmp/2026/12/20/DC-026*/scripts/05-intervals.py` initially reported `json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)`. The Rust harness prefixes the first JSON record with a test name ending in `intervals`. The parser had split on the first occurrence of that word. Splitting from the right recovered the first JSON record. The corrected script printed all twelve cases.

An initial remote grep used nested single quotes for the phrase `materialized target scores`. The remote shell split it into words and printed `grep: target: Is a directory` and `grep: scores: No such file or directory`. The corrected `grep -H -F "logits probe requires materialized target scores" graph.log direct.log` found exactly the expected worker diagnostic in both runs.

### What I learned

Graph replay saved essentially no time by fusing the multiply for one row. At widths 12 and 16 all measured pairs favored staging. The extra data pass alone cannot predict the result. The current implementation avoids storing an entire temporary score matrix and preserves the read-only contract. The alternative's input initialization cost was outside the timed interval.

### What was tricky to build

The last four-position verification returned three callbacks because the requested output length was reached. A counter based on callbacks would have omitted one projected row. The shared 43-token prompt, eight four-position verifications and one initial projection explain the 33-row total. A mode with an event predicate need not produce any selected events. On this workload the normal 0.25 threshold matched none, so its comparison cannot quantify the cost of sending a populated page.

### What warrants a second pair of eyes

Check the paired intervals in the raw log and verify the staged arm's private scratch semantics. The launch test uses an ascending synthetic row, while the invocation comparison uses actual target scores. Another long-running inference process remained resident on the host. The session coordinated exclusive access among these benchmark jobs but did not establish that the device was otherwise idle.

### What should be done in the future

A multi-block partition per row would permit a separate comparison of partial-selection concurrency and the cost of an additional merge. The present measurements establish no benefit for unmeasured shapes or workloads. DC-027 owns the threshold and transport comparisons.

### Code review instructions

Read `crates/cuda/src/logit_jit/rows/tests.rs` beside the measured output. Compare the `gb10_fused_and_materialized_intervals` timing boundaries to `gb10_order_guards_and_resets`. Reproduce the saved results with both ticket analyzers. The service logs and publication history live under DC-027.

### Technical details

The first graph execution of the ordinary probe spent 54,946 µs in compilation, 78 µs loading the module, 1,934 µs capturing and instantiating the verification graph and 329 µs uploading and waiting. The upload and capture figures cover the full graph. After reusing the first mode each of those four fields was zero. Driver settings were Qwen4 HF with DFlash 2, one slot, a 4,096-token context, prefill chunk 512 and seed 42.

## Step 7. Publish the report and close the ticket

The go-go-parc repository now contains the technical report and the remote main branch includes its commit. All DC-026 tasks are checked and the ticket has status complete.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Publish a standalone explanation of the implementation, experiments and limits.

**Inferred user intent** — Leave a durable reference that another engineer can read without the development conversation.

**Commit (vault)** — `3911c0526507e9a94399e0830b79595f02bdcff2` — DC-026: Compiling read-only score reductions for Qwen4

### What I did

- Rechecked the draft against the source and both sets of raw measurements. Revised the explanation of the fixed capacity, stage order, binary64 margin and event-selection controls. Added the direct caller's materialized-head requirement beside the standalone example.
- The coordinating agent installed the report at `Projects/2026/12/20/PROJECT REPORT - DC-026 - Compiling read-only score reductions for Qwen4.md`, committed it, pushed the vault and confirmed the revision on remote main. I verified the vault commit with `git -C /home/manuel/code/wesen/go-go-golems/go-go-parc show --stat --oneline 3911c0526507e9a94399e0830b79595f02bdcff2`.
- Updated the task list and related files through docmgr. The close operation returned `Ticket status: complete; operation: close-cde1538e71ba81a19a67d4de85884292 (committed)`.

### Why

The row-reduction result changes direction across candidate widths. The report therefore includes a paired timing table and a separate service comparison, each with explicit units, inputs and controls.

### What worked

The published note contains 237 lines with the complete worked example, code references, launch ordering, lifetime analysis, validation results and reproduction commands. The command comparing the compiled example against `tests/rows.json` produced no diff.

### What didn't work

No publication failure. The corrected capacity calculation and the interval parser issue are documented in Steps 5 and 6.

### What I learned

An aggregate throughput measurement and a synthetic operation comparison can point in different directions. Stating which work each timer covers is essential to interpreting both.

### What was tricky to build

A strong and incorrect interpretation of the threshold workload would attribute the observed cost to sending 33 detail events. The normal threshold selected zero, while the zero-multiplier correctness test produced 33. The report distinguishes those two cases.

### What warrants a second pair of eyes

Review the measurement boundaries and the separate interpretation of the 32-row capacity case. The live distribution and event transport are documented further in DC-027.

### What should be done in the future

No DC-026 implementation tasks remain. Additional event-payload measurements belong to the DC-027 experiment.

### Code review instructions

Start with the published report's reproduction section. Cross-check the device results under this ticket and the invocation records under DC-027.

### Technical details

The close journal is `.docmgr-operations/close-cde1538e71ba81a19a67d4de85884292.json`. The code, evidence and independent vault revision are all identified in this diary.
