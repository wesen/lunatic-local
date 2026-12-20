---
Title: Diary
Ticket: DC-020
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/mode_graphs.rs
      Note: Bounded graph store and tests
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Graph selection and launch counters
    - Path: repo://ttmp/2026/12/20/DC-020--gpu-execution-reuse-and-concurrent-mode-scheduling/scripts/switch.py
      Note: Switching benchmark and independent reducer
    - Path: repo://ttmp/2026/12/20/DC-020--gpu-execution-reuse-and-concurrent-mode-scheduling/various/switching.txt
      Note: Matched direct and graph measurements
ExternalSources: []
Summary: Measure scheduling and reuse compatible CUDA execution resources while keeping model state isolated.
LastUpdated: 2026-12-20T11:02:38.932005706-05:00
WhatFor: Implementation, training and independent review of DC-020
WhenToUse: Before editing or validating this part of programmable inference
---

## Step 1: Define the implementation boundary and deliver the guide

Measure scheduling and reuse compatible CUDA execution resources while keeping model state isolated. I created the ticket, linked its source files, and uploaded its intern guide before implementation.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets, Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each ticket).
>
> Then mplement the tickets, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket is finished,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and measure DC-020, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — Design checkpoint against `d5e4754`

### What I did

Replayed the order of DC-016 model configurations and inspected CUDA capture sites.

### Why

Only compatibility changes that force recapture should cost another graph build.

### What worked

The archived sequence predicted 15 modeled misses for each tested capacity.

### What didn't work

That sequence does not identify the benefit of a second resident configuration.

### What I learned

Explicit A/B alternation is necessary to test the intended reuse.

### What was tricky to build

A graph match cannot authorize reuse of the prefix of a different model intervention.

### What warrants a second pair of eyes

Check retained device addresses and graph retirement order.

### What should be done in the future

Implement the listed tasks, run the acceptance experiments and publish the measured results.

### Code review instructions

Start with `ttmp/2026/12/20/DC-020--gpu-execution-reuse-and-concurrent-mode-scheduling/design-doc/01-implementation-guide-for-gpu-execution-reuse-and-concurrent-mode-scheduling.md` and follow the linked files. Compare the guide to baseline `d5e4754`.

### Technical details

Ran `docmgr` against the repository ttmp root. `remarquee upload bundle` confirmed `OK: uploaded` under `/ai/2026/12/20/DC-020`.

## Step 2: Keep two compatible CUDA configurations resident

I replaced the two independent graph invalidations with one selection after the runner binds both programs. Returning to the previous configuration can now reuse its executable while retaining the existing conservative checks for numerical prompt state. The CPU tests passed after I corrected one mistaken eviction count. The first Spark release build compiled. Live reuse and throughput still require a hardware experiment.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Bound execution resources independently of registered names, preserve program isolation and produce request-level evidence of switching costs.

**Inferred user intent** — Switch programmable behavior on a shared inference engine without loading another copy of the model or mistaking stale model state for an optimization.

**Commit (code)** — 5b05cdf

### What I did

- Inspected `CudaGraph::Qwen4Hf` in `crates/serve/src/lib.rs` and both Qwen4 CUDA implementations. The named path is the safetensors runner. `CudaEngine::Qwen4Tp1` uses the separate GGUF implementation.
- Added `crates/cuda/src/mode_graphs.rs`. Each selected or previous entry owns its one-row and verification executables. Device buffers, revisions and prompt checkpoints remain outside these entries.
- Reused the operator-validated activation descriptor by deriving `PartialEq` on `Spec`, `Operation` and `Site`. The key includes the exact bit pattern of a steering scale. Captured kernels use a null vector pointer unless the plan actually steers.
- Updated the two capture sites, diagnostic graph checks, request binding and error cleanup in `crates/cuda/src/qwen4_runner.rs`. Exposed a serializable snapshot on the HF runner with cumulative counters, current resource gauges and the variants first captured for this request.

### Why

Two configurations are sufficient for an A, B, A round trip. An unbounded map keyed by installed program names could retain resources after many revisions. An entry keyed by a whole mode revision would duplicate executables across equivalent host observers. A pointer to the bias table can stay fixed while the numerical table changes, so the graph key cannot replace the route and intervention revisions used by `begin_prompt`.

### What worked

- `cargo test --locked --offline -p cuda --lib --no-default-features` passed eight tests, including three new cache tests. The launch matrix covered 50 variants per configuration and verified a maximum of 100 resident handles after a third configuration displaced the oldest one.
- The coordinator reported that the first CUDA release build on Spark passed. It used the new HF accessor and cache implementation. This confirms compilation only.
- `git diff --check -- crates/cuda crates/inference-programs/src/activation.rs` passed for the tracked edits.

### What didn't work

- The local probe `tmux -L dc020 new-session -d -s mode-check` with the test command could not create the sandbox socket. It reported `error connecting to /tmp/tmux-1000/dc020 (Operation not permitted)`. The approved tmux invocation ran the tests and I closed the dedicated shell afterward.
- `cargo test --locked --offline -p cuda --lib --no-default-features mode_graphs` failed one assertion in `activation_aliases_share_but_captured_values_and_sites_do_not`. The diagnostic was `left: 7` and `right: 6`. Every activation descriptor alternates with disabled execution. The final retained pair therefore contains the eighth descriptor and the disabled configuration. The other seven activation entries have been retired. I expressed the expectation as the number of distinct descriptors minus one and reran all eight tests.
- The order-only DC-016 analysis in Step 1 found 15 misses at capacities one, two and three. The seven-entry control had seven misses. This does not predict measured capture counts because several graph variants can belong to one configuration.

### What I learned

The application can count a change of mode, a change of execution configuration, a graph capture and a prompt miss independently. An alias can change only the mode. A route revision with the same table layout changes the prompt identity while retaining the graph. Evicting an empty entry in direct mode retires no graph.

### What was tricky to build

The two previous binding functions dropped graphs at different points in request setup. Selecting between them would create an unused intermediate combination on requests that change both. The new code selects once after both bindings succeed. On a setup failure it clears the active route flags and drains outstanding stream work. On a generation error it invalidates the prompt and drains the stream. Executables are declared before the buffers they reference so that the runner drops them first.

### What warrants a second pair of eyes

Review all new host-by-value arguments when changing the kernels. Check that pointer-bearing buffers remain stable for a runner's lifetime. The historical `activation_graph_resets` field now counts retired activation configurations that held executable graphs. A descriptor switch with a retained entry no longer drops those handles.

### What should be done in the future

Run fixed, alternating and concurrent requests under the authenticated API with a prompt-hit control and the same prompts on a direct server. Collect request attribution before calculating any counter differences.

### Code review instructions

Read `ModeGraphs::select` and the three tests first. Follow `Qwen4Cuda::generate_inner` through `ensure_graph_m1`, `run_df2_round` and `begin_prompt`. Inspect `activation_site` and `launch_moe_and_shexp` for captured pointer and scalar arguments.

### Technical details

A cold first launch counts once under `captures`. `replays` counts later launches. `direct` covers uncaptured decode and verification calls. The per-request `captured_variants` array stores only newly instantiated variants, with verification width, context, head and score-output presence or the one-row context. The benchmark can identify recaptures from this bounded evidence without making the server retain an unbounded history. `Context::mem_info` is sampled on demand outside the decode loop.

## Step 3: Drive alternating and overlapping requests through the streaming client

I built a matched HTTP panel and an offline checker. The client sends 114 requests in a fixed experiment schedule. Local synthetic tests exercised the client calls and the reducer separately. The measurements on the DGX Spark remain a separate validation step.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Evaluate whether GPU execution is reused across requests and whether overlapping callers see the right programs and measurements.

**Inferred user intent** — Make the cost of mode switches measurable without hiding the effect of prefill or queueing.

**Commit (code)** — 5b05cdf and 20a9d47

### What I did

- Compiled the six existing control programs and `scripts/audit.ts` into `scripts/programs.json` with `python3 -B switch.py prepare > programs.json` in this ticket's scripts directory. The harness runs on the Spark with the Python client and this artifact file. Node is needed only at preparation time.
- Used the actual `infer.Client.install`, `infer.Client.infer` and `infer.Client.warmup` interfaces. The script resolves three read-only activation descriptors against the supplied canonical model path and pins all mode revisions returned by installation.
- Added `scripts/switch.py check` to verify execution counters, raw delivered IDs, output fingerprints, activation measurements, route totals, cache reuse, per-request revision and client overlap. The order used to subtract counters comes from the server's job sequence. Two client workers start each concurrent pair with a common barrier.
- Added `scripts/test_switch.py` to verify the reducer against a full synthetic direct-execution panel and deliberately inconsistent records.

### Why

The first warmups displace startup captures using different probe configurations and a different prompt. The subsequent A, B, A, C, D, D, B sequence checks return to a retained configuration, bias-table replacement, prompt invalidation and a forced eviction. The ordinary decode panel touches the greedy single-row variants. The activation panel compares two layers and a distinct program with the same layer-zero descriptor.

The timed panels pair fixed A and fixed B controls with alternating, compatible and concurrent submissions. The second pass reverses panel order and the jobs within each pair. Every warm panel uses the same prompt as its immediately preceding prime. The two cold prompts differ from the prime and each other. The reducer checks reported hits on each transition rather than assuming the intended experiment happened.

### What worked

- A two-thread Python probe used `ThreadPoolExecutor`, `Barrier` and `perf_counter_ns` successfully. Both workers crossed the barrier.
- An in-process probe patched only `infer.Client._open` to supply synthetic responses. The SDK performed 134 actions comprising ten registrations, ten publications and 114 invocations. Of these invocations 36 used the real warmup client method. The synthetic authorization value did not appear in the captured output. This exercised serialization at the event and SDK boundary without a live server.
- `python3 -B -m unittest test_switch -v` passed all three reducer tests. The negative controls rejected a changed token with an unchanged text digest, a wrong activation layer, a stale checkpoint, a changed revision and a broken sequence.

### What didn't work

The first `python3 -B -m unittest test_switch -v` run reported `AssertionError: ('prime/forward/cold/fixed-a', 'A', {'prompt_tokens': 36, 'completion_tokens': 32, 'cached_tokens': 0})`. The synthetic fixture treated a warmup preceding a cold pair as a cold request itself. This prime actually followed another job using the same input. I corrected the fixture to determine priming reuse from the previous prompt and reran the tests without weakening the check.

### What I learned

The operator's execution counters are cumulative while the captured variant list belongs to one request. Combining these fields permits an exact count of repeated captures for the known configurations in the panel. A caller's local submission order does not identify which request the worker served first.

### What was tricky to build

A fixed time span for both clients must be measured from the first submission to the final completion. Using the sum of the clients' elapsed times would double-count overlap. The reducer also checks that each pair labeled concurrent actually overlapped at the client. It keeps worker duration, queue delay and time to first nonempty text separate.

### What warrants a second pair of eyes

Check the server job sequence against FIFO admission on the dedicated single-slot server. Check the exact resident counts and compare the direct and captured runs before interpreting latency. Free memory includes other activity on an integrated device. A decrease in reported free memory cannot be attributed solely to retained graph handles.

### What should be done in the future

Run the following commands on two isolated server invocations with otherwise identical settings. The second server starts with `Q4_NO_GRAPH=1`. Use a disposable local credential for the test. Keep private access files and credential strings outside the archive.

```sh
python3 -B switch.py run --url http://127.0.0.1:PORT --token SYNTHETIC --model ../q4 > graph.jsonl
python3 -B switch.py run --url http://127.0.0.1:PORT --token SYNTHETIC --model ../q4 > direct.jsonl
python3 -B switch.py check graph.jsonl direct.jsonl
```

### Code review instructions

Start at `schedule` in `scripts/switch.py`. Follow the selected names to `MODES` and the physical configuration labels in `CONFIG`. Cross-check the terminal usage against `delivery_id` in the worker and `round_end` in the runner. Compare the direct and captured rows by scheduled job identity while calculating execution deltas in the worker's order.

### Technical details

The panel uses the guide's 32-token example. Even if each verification round yields one output, its delivery events plus its round events fit well inside the existing 256-event queue. The 18 preliminary jobs exercise setup and return to an evicted configuration. The next 32 panels each have a prime and two measured jobs. The measured subset contains 64 jobs. Forward and reverse pairs are small matched controls and cannot resolve general throughput or tail-latency claims.

## Step 4: Compare the same 114 jobs on two execution paths

I ran the schedule on a pair of isolated single-slot Qwen4 DFlash2 servers on the GB10, one at a time. The reduction matched every job across graph and direct runs.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Implement and measure DC-020, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — 5b05cdf

### What I did

Compiled the release runner and API on bling. Ran the test at the same model, draft, context 4096, prefill chunk 512 and loopback port 18764. Restarted our test service with `Q4_NO_GRAPH=1` for the direct control.

### Why

A graph count alone cannot establish equivalent inference. Every matched request also needs raw token IDs, widths, decoded text, summaries and probes.

### What worked

All 114 pairs passed. The first A/B/A sequence captured once per configuration and then reused A. The graph run contained 12 captures including five recaptures across the full schedule. After its first request the run registered 1,184 replays.

### What didn't work

A second configuration does not cover all the configurations in the experiment. Eight evictions occurred and five captures repeated a previously seen variant. Concurrent submissions still waited behind the current generation.

### What I learned

Warm fixed A yielded 130.268 tokens/s and alternating A/B 129.696. The mixed concurrent case averaged 123.513 ms waiting and 244.821 ms of service. This is evidence for compatible reuse at a single slot.

### What was tricky to build

The graph key for route bias is compatible across C and D. Their revisions still require a cold prefix. The D repetition reused 36 prompt tokens. Operator sequence is assigned at completion while the engine is locked.

### What warrants a second pair of eyes

Check the limited paired sample count and the free-memory range. It is a device-wide observation. It does not isolate memory attributable to graphs.

### What should be done in the future

Extend the study to longer outputs and a varied distribution of interventions. Leave multi-slot promotion subject to independent state equivalence.

### Code review instructions

Read `scripts/switch.py` and compare `various/switching.txt` with the two JSONL files. Run the reducer and its negative controls.

### Technical details

Ran `python3 -B scripts/switch.py check various/graph.jsonl various/direct.jsonl` from the ticket. Raw streams exclude credentials. The direct run reported 1,195 direct launches after the first job.

### Project report publication

I rendered the report diagram with Mermaid, checked the staged note and pushed only the new report in go-go-parc commit `df555bc`. The remote main branch matched that commit. The report is stored at `Projects/2026/12/20/PROJECT REPORT - DC-020 - Measuring the cost of switching inference modes on a DGX Spark.md`.
