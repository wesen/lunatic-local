---
Title: Diary
Ticket: DC-025
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and publication history for DC-025."
LastUpdated: 2026-12-20T18:53:57.578414387-05:00
WhatFor: "Trace the evidence and open work behind the guide."
WhenToUse: "Use before running a new performance panel or attributing a throughput change."
---

# Diary

## Step 1. Separate workload effects from an optimization

I followed the fitted width comparison from the DC-011 collector into the archived evaluation, then compared its clock and prompt controls with the newer score-map experiment. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Follow-up (verbatim)**

> so what are the "real" benchmarks?

**Assistant interpretation** — Write and deliver the guide for DC-025 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/paired.py` and `tools/decoding-compiler/capture.py` with the other sources linked in the guide.
- Ran `python3 ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/01-clock-comparison.py`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

A difference in timing scope or cache priming can exceed the effect attributed to a compiler. Keep mixed, counting and interactive workloads separate.

### What worked

The same stock runs yield 110.872 pooled HTTP tokens/s and 120.392 when individual rates are averaged. The DC-024 scale panel matched 144 out of 144 draft candidates per arm. The later breakdown gives 168.22 stock and 171.17 fitted for the single coding prompt across both orders. The historical protocol tests passed all five cases. The archived reducer reproduced the 60.62 ordinary and 115.584 fitted pooled rates.

### What didn't work

No execution failures in the final ticket experiment. The paired.py client uses a private program socket. The Relay SDK is a different transport. Record both labels explicitly.

### What I learned

The earlier pilot and the held-out study used different binaries. The same workload also yields different rates when pooling time or averaging request rates.

### What was tricky to build

The 13 first turns were each repeated. They are not 26 unrelated workload samples. I retained paired order and added a separate cold and follow-up coding trial to the design.

### What warrants a second pair of eyes

Check that the proposed revision join does not include build identity as a matched dimension and that divergent completions stay visible.

### What should be done in the future

Freeze model and tokenizer identities, prompt sets, binaries, schedules and cache protocol. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-measuring-qwen4-throughput-on-comparable-workloads.md). Inspect [the probe](../scripts/01-clock-comparison.py) and compare the saved output. An existing baseline check is `python3 -B ttmp/2026/12/19/DC-011*/scripts/test_paired.py`.

### Technical details

Start here before interpreting any subsequent performance claim. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-025 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-025 Qwen4 performance baselines.pdf -> /ai/2026/12/20/DC-025
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Freeze model and tokenizer identities, prompt sets, binaries, schedules and cache protocol.

## Step 3. Freeze two executables and launch the held-out experiment

I checked every extant candidate executable in the previous experiment directories against the DC-011 manifest. The measured 65568f6 binary was no longer there. The controller definitions and question file were intact. I built that revision again and launched both panels in private subdirectories on the same Spark. These runs compare two builds under the same protocol.

### Prompt Context

**User prompt (verbatim)**

> Implement, and commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After eac ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).
>
> Use subagent if appropriate

**Assistant interpretation** — Implement the DC-025 benchmark ticket, publish measurements with reproducible controls and explain their interpretation in a project report.

**Inferred user intent** — Separate real interactive service behavior from decode throughput and establish a reference for subsequent GPU work.

### What I did

- Staged `git archive 65568f6 Cargo.toml Cargo.lock crates` under `/home/manuel/data/lunatic-spark/dc025-5179ac4/old`. Built in tmux with `cargo build --offline --locked --release --no-default-features --features cuda -p lunatic-local --bin lunatic-local`. Copied the existing 5179ac4 executable from the DC-024 checkout and built `perf_qwen4_cuda` from a clean archive of the same revision.
- Hashed all eleven target shards, one draft shard, the tokenizer, configuration and index files on disk. Compared the applicable entries to DC-011. The other model in its manifest was a dense negative control outside this Qwen4 run. Verified the same program, schedule, collector and input bytes.
- Added `scripts/panel.py` around the historical `paired.acquire` entry point. Each panel gets a private socket, fresh server, 4,096 positions, 512-row chunks, one slot and exclusive output files. The loopback port is 18825. Ran 5179ac4 first and queued the rebuild immediately behind it in tmux session `dc025-panels`.

### Why

The archive alone cannot establish a build effect because machine activity and software could have changed. Running one frozen collector twice also removes differences in how the two datasets were timed. A new fit would invalidate the held-out comparison.

### What worked

The GB10 CUDA probe reported sm_121, driver 580.178.04 and 90.23 GiB free. The old build completed in 31.50 seconds and the profiler in 41.12 seconds. The first measured writing request returned 64 IDs after reusing all 62 prompt tokens. Node 26 on the Spark imported the frozen workbench `runTurn` successfully.

### What didn't work

`./current info ../q4 --ctx 4096 --slots 1` printed `Error: No such device (os error 19)`. The target is a Hugging Face directory. I verified capacity with the CUDA probe and actual server startup. The historical release SHA-256 began with `ee439188`, the rebuild begins with `aecc2cc8`, and the DC-024 executable with `e5f7e40f`. Only the source revision was reproduced for the historical executable.

### What I learned

The archived collector's self-checks still work with the current operator and recorder. Each program's digest must also equal the original archive because a consistent but changed artifact bundle would otherwise pass a local comparison.

### What was tricky to build

The original runner expects relative model paths and reads every frozen artifact from its working directory. I kept that convention and copied the same inputs to both workspaces. The launcher verifies the actual historical manifest before starting a new socket. The transfer includes no transcript or operator credential.

### What warrants a second pair of eyes

A pre-existing workbench server remained resident. The two builds run consecutively, so a thermal or concurrent load change during the panel could be confounded with build order. The fresh profiler compilation overlapped the first part of the current panel. Keep those observations in the report.

### What should be done in the future

Inspect both full panels against the archive, run the typed API fixtures, collect the stream timeline, and test the actual generated code.

### Code review instructions

Read `scripts/panel.py` with `DC-011/scripts/paired.py::acquire` and `::trial`. Verify that all 14 arms use the same recorder and that attachment replacement and draining are outside measured HTTP time.

### Technical details

The acquisition records wall time using Python's monotonic performance clock. Each historical arm has two orders over 13 first turns. The measured request follows an identical same-policy prime. The manifest lists full digests. The model IDs in the question file and pinned tokenizer establish the inputs, while the recorder supplies the actual output IDs.

## Step 4. Compare full panels and record live workbench tasks

The 5179ac4 run completed 364 measured calls with matching completion IDs and matching finish reasons against the original archive. All 364 achieved full prompt hits. I added a reducer that retains failed joins and distinguishes a speed comparison with equal output from a descriptive rate after a divergence.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Collect the same short inputs through the typed endpoint, run the workbench on a substantive coding task, and keep stream and quality measurements inspectable.

**Inferred user intent** — Distinguish saturated verification throughput, observed user response time and task completion.

**Commit (code)** — `0a9dc54` froze the historical collector and input identities.

### What I did

- Added `measure.py` for matching question IDs, order, family and arm. Reused `estimate.check_invocations`, `first_difference`, `family_summary` and `percent_change` from DC-011. Added seven offline controls in `test_measure.py`.
- Staged the archived DC-010 gap profiler and DC-024 counting collector on the Spark. Added `05-typed.py` for the mixed API panel and exact request replay, `06-relay.mjs` for live turns and `07-acquire.sh` for serial acquisition. Queued them behind the rebuild using `tmux new-session -d -s dc025-next`.
- Added `08-browser.py` for interactions under Chrome's sandbox with a network-disabled context and a separate opaque origin for each version. The board uses one fixed puzzle so the expected behavior of three individual keys is known.

### Why

A 64-token run cannot produce an editable application. The new test uses 8,192 tokens per call, the workbench default. A 32,768-position context accommodates three such calls and another budget for the initial prompt and prior messages. The actual usage and completion reason determine whether each request fits. For the short mixed workload I kept 4,096 positions and the original per-call budget of 64.

### What worked

- `python3 -B scripts/test_measure.py` passed all seven controls. An identical pair yields zero gain and a zero-width interval. The controls also detect a changed delivered ID, prefix, prompt digest, missing row, missing finish and lost observation. All five DC-011 protocol tests passed.
- Measured HTTP rates for ordinary, stock, fitted and prior-routing arms were 60.673, 110.440, 115.751 and 114.081 tokens/s. The fitted gain relative to stock was 4.809 percent. The paired family interval was 1.654 to 8.377 percent.
- A local mock stream through Node's native TypeScript loader and the real page implementations produced successful create, read and update receipts in order. The Chrome smoke check clicked the test button and observed its text change to 1. These were setup tests, separate from the model-generated artifacts.

### What didn't work

Playwright's default `p.chromium.launch()` reported `Executable doesn't exist at /home/manuel/.cache/ms-playwright/chromium-1124/chrome-linux/chrome`. The installed browser at `/opt/google/chrome/chrome` then reported `setsockopt: Operation not permitted (1)` in the workspace sandbox. The elevated local probe started Chrome 138.0.7204.168 with its own browser sandbox enabled. The browser test retains that configuration and blocks networking.

### What I learned

The production turn loop sends a fresh request for each tool round. The page tools already know how to store versions and compute diffs. A Node harness can execute those exact definitions with an in-memory workspace, record every body and receipt, and feed the saved requests back through `Client.infer` without repeating the tool side effects. The first complete HTML doctype in a tool delta provides a reproducible timestamp independent of the model's introductory prose.

### What was tricky to build

The browser normally rebuilds a workspace header as objects change. That would change the start of the next request. I kept the header fixed at ask mode, appended the artifact ID and receipts to the transcript, and supplied the same frozen example project. Only the three artifact operations are approved. The live path executes repository code from the frozen revision. Model HTML is stored as a string and only rendered in the isolated browser check.

### What warrants a second pair of eyes

The historical endpoint exposes prompt lengths and delivered IDs. Matching request bytes, template, tokenizer, prompt length and cache hits establish a controlled input, although the API does not expose the encoded prompt ID vector. The bootstrap draws whole questions with replacement. Aggregate rates can still vary with build order.

### What should be done in the future

Join the rebuilt arm, examine the marked and unmarked traces, test both real artifact versions and report cold, repeated and partially cached calls separately.

### Code review instructions

Start with `measure.failures` and `compare`. Run `python3 -B scripts/test_measure.py` from the ticket. Inspect `06-relay.mjs` for the approved operations and `08-browser.py` for isolated conflict cases.

### Technical details

The fixed-output pooled gain equals old summed duration divided by new summed duration minus one. The same 3,900 family draws from DC-011 are used for both builds. A mismatch retains the descriptive measurements and suppresses the interval. The worker reports service durations, while HTTP time covers the whole stream. The mixed collector records usage, ordered IDs and rounds on every prime and every measured request.

## Step 5. Reconcile the three held-out panels and measure the exposed GPU gap

The old build completed 364 measured calls and the same number of priming calls. Every measured output, stop reason and verification plan matched across both builds and the historical archive. The matched stock rate decreased from 112.444 to 110.440 tokens/s. I kept the sign and uncertainty of that result even though it rules out the proposed interpretation of 162 tokens/s as a compiler speedup.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Establish the comparable baseline, measure the cost of a generated logit operation and quantify the fraction of time potentially recoverable by changing submission.

**Inferred user intent** — Identify which optimization can affect end-to-end performance.

**Commit (code)** — `37d6341` introduced acquisition and comparison scripts and saved the current panel.

### What I did

- Rebuilt all 16 fixed and fitted artifacts in an empty directory with `scripts/04-prepare.py`. All digests matched the original definitions. Added `scripts/03-runbook.md` with replication steps.
- Joined 65568f6 and 5179ac4 on the complete schedule. Both old and new panels agreed with the DC-011 archive on all 364 keys. Counted differing ordered position, requested width, effective width, matches and callback signatures.
- Ran the original DC-010 `00-run.sh` in the new private space. Captured graph, direct and Nsight Systems runs. Re-ran `02-bound.py` on the authoring host and verified identical output with diff.
- Ran the frozen DC-024 `06-live.py graph` and `06-live.py direct` in fresh servers. Checked archive labels, programs, usage, finishes, token IDs and rounds. Used the first graph invocation to separate compiler and graph setup clocks.

### Why

The observed throughput differences can arise from different speculative decisions. Timing the direct submission interval alone would also count GPU work already underway. The stream markers and CUPTI intervals both identify exposed delay independently of host submission time.

### What worked

- The two-build stock HTTP change was −1.783 percent with a paired interval of −3.375 to −0.104 percent. The fitted policy changed by −0.412 percent with an interval of −2.187 to +1.200 percent. The build comparison is sensitive to machine drift because the candidate ran first.
- The fresh stock and fitted arms respectively used 536 and 512 rounds. Each delivered 1,554 tokens. The fitted rule used 3,128 verification positions against stock's 3,168. Both held-out collectors reported no losses. The 65568f6 executable used the same tokenizer and weight identities as the archive.
- All 374 profiled launches joined. Across 244 warm launches the profiler attributed 5.0824 ms of 6,291.943 ms to gaps. Charging all of that time gives a 0.0808 percent speed ceiling. CUDA event pairs yielded 1.635 ms over 3,134.761 ms, a 0.0522 percent ceiling. The largest conservative per-case bound was 0.0963 percent.
- DC-024 graph and direct runs reproduced the archive's observed IDs and ordered rounds. The six graph pairs comparing Program with Scaled had 144/144 matches on each side. Median client rates were 161.812 and 161.259 tokens/s. The clamped arm diverged in all six and measured 115.660 tokens/s with 132 matches among 216 proposals.

### What didn't work

`docmgr doctor --root ttmp/2026/12/20 --ticket DC-025 --fail-on warning` returned `doctor checked zero documents for ticket "DC-025"`. A relative `--root ttmp` produced `ticket not found: "DC-025"`. The absolute path from `realpath ttmp` resolved the same workspace and passed all checks. The profiler exported the requested CUDA records. The host did not provide every optional tracing facility.

### What I learned

The host spent 172.558 ms submitting 122 marked warm direct rounds and just 0.845 ms submitting their graph equivalents. Synchronization consumed 2,967.697 and 3,121.620 ms respectively. Device work overlaps submission. The direct-to-graph reduction in host submission time therefore does not translate directly into an equal reduction in decode time.

### What was tricky to build

The first score-map execution included 43.890 ms of runtime compilation, 0.084 ms of module load, 1.835 ms of capture and instantiation and 0.337 ms of upload synchronization. Those costs belong to first use. Warm timing starts only after the relevant controls are resident. Each CUDA marker duration and corresponding profiler gap uses its own denominator to avoid counting a host and device interval twice.

### What warrants a second pair of eyes

The three profiling cases use different selectors and prompts from the 13 held-out questions. Their upper bound applies to the measured graph gaps on those cases. It does not limit savings from changing work inside a graph. In all three cases cold output IDs matched the warmed IDs but the cold plan differed.

### What should be done in the future

Finish the typed mixed run, check both live and replayed workbench requests and publish the user's task-level outcome.

### Code review instructions

Inspect `scripts/run-65568f6/acquisition.json`, `scripts/identities.txt`, `scripts/gaps/results.txt` and `scripts/counting/`. Verify the exported timing intervals with DC-010's `02-bound.py`. Reproduce the historical comparison with `measure.historical()`.

### Technical details

All three panels used the same public input bytes. Each build averaged over 13 paired questions, preserving both orders per bootstrap draw. The rate change uses the ratio of summed times after equality checks. The graph gap ceiling divides the charged time by the remaining decode time.
