---
Title: Investigation diary
Ticket: GB10-001
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/build.rs
      Note: CUDA target selection
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Architecture name and lookup
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-13T18:26:48.352624753-05:00
WhatFor: ""
WhenToUse: ""
---
# GB10 investigation diary

## Step 1: Establish a runnable baseline

I started from the build and driver lookup because a fast kernel cannot help a binary that fails to select its modules. The GB10 accepted every translation unit with the architecture-specific target. A one-line change in a temporary clone was sufficient to start the native model.

### Prompt Context

**User prompt (verbatim)**

> Analyze this, and work out how to do a killer optimized kernel for the GB10 dgx spark at manuel@bling.local .
>
> Then report. you can use online resources and all kinds of stuff.

> you can use git history or so to figure out the philosophy and techniques used for the project itself

> the optimization philosophy, you can look at what people do today for the gb10 online, high quality resources and projects and all. compare the speeds and such.

> Yes, copy those files and run the tests

> you can clone the repo over there as well, since it's probably better adapted.

> keep a ll scripts and experiments in te scripts folder of the docmgr ticket, and commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

> Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.

**Assistant interpretation** — Research, prototype, measure and teach. Keep production changes reviewable in the ticket.

**Inferred user intent** — An engineer should be able to reproduce the result and decide which optimization is worth implementing.

### What I did

- Checked both revisions at 3b3fc97. Used an isolated SSH scratch directory and tmux sessions. Read the CUDA history, notably 1a09a7c, 3637920 and b59fe64.
- Pinned docmgr to the local root because the inherited configuration pointed to an unrelated repository.
- Generated the lookup header with the actual build script. Probed CUDA properties and driver module loading with scripts 01 through 03. Built the CLI and benchmark with script 00 in the remote clone.

### Why

The device query and cubin tag are separate decisions. Passing an NVCC flag alone cannot fix a missing table match. The repository already accepts an explicit target list.

### What worked

- CUDA 13.0.88 on AArch64, driver 580.178.04, 48 SMs, 24 MiB L2. All 14 native modules loaded. The optimized dev profile built with Rust 1.100.0 in 24.68 seconds.
- `git apply --check` accepted the captured patch locally. Native model execution confirmed lookup from Rust.

### What didn't work

- `ssh -o BatchMode=yes -o ConnectTimeout=7 manuel@bling.local` initially reported “Name or service not known”. Escalated access worked. Automatic review separately blocked source export. The user explicitly approved the transfer before I retried it.
- `bash 03-compile.sh` produced “Instruction 'cvt with .e2m1x2' not supported on .target 'sm_121'” and “sm_120a/moe.cubin CUDA_ERROR_NO_BINARY_FOR_GPU”. See the selected diagnostics in 03-results.txt.
- `CUDA_ARCHS=sm_121a ~/.cargo/bin/cargo build --locked --release --no-default-features --features cuda --bin perf_inkling --bin lunatic-local` spent several minutes in rustc optimization. The first premature invocation of `bash 04-run.sh baseline` printed “repo/target/release/lunatic-local: No such file or directory”. Used the optimized dev build for measurements. NVCC still uses -O3.
- `repo/target/debug/lunatic-local info /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --slots 1` returned “Error: No such device (os error 19)”. The info handler opens a GGUF file. Checked available system memory and proved this configuration with perf_inkling before serving.

### What I learned

The release archive and a native source build have different requirements. This test used the native checkpoint already present on the host. No GGUF conversion was involved.

### What was tricky to build

The noninteractive SSH shell could not find Cargo by name. The installed executable worked by its explicit path. Using the actual table generator avoided reproducing the Rust constant parser.

### What warrants a second pair of eyes

The local patch changes only the tag for Other(121). A production implementation should test the round trip through device lookup and graph execution.

### What should be done in the future

Keep an AArch64 build and driver-load smoke test when releasing a Spark binary.

### Code review instructions

Start with runtime.rs at Sm::arch_name and cubins_for_arch. Read resolve_target_archs in build.rs and compare 00-sm121a.patch against 03-results.txt.

### Technical details

The working build selects sm_121a explicitly. It retains the driver API loader and compiled ELF tables. Scratch data lived under /tmp/lunatic-gb10.owaSPL0F on bling.local. The ticket carries sources and selected results, excluding build products and checkpoints.

## Step 2: Find the expensive work and test the obvious changes

I measured whole requests before deciding whether to rewrite a kernel. The expert projections accounted for over half of the summed kernel duration during speculative rounds. The three-stage CUDA code was already close to a simple streaming read, so I tested whether I could remove staging overhead without sacrificing locality.

### Prompt Context

**User prompt** — See Step 1, particularly the requests for the project's philosophy, comparison and retained experiments.

**Assistant interpretation** — Measure the actual deployed path, isolate its arithmetic and show which improvements survive real workloads.

**Inferred user intent** — Avoid spending weeks optimizing a resource that has little headroom.

**Commit (code)** — a2ff22d, “research(gb10): prove native SM121a module loading and record the Spark port”.

### What I did

- Ran the dev-profile equivalent of `bash 04-run.sh baseline` then `bash 04-run.sh profile` in tmux. The archived script now uses the exact debug directory containing the optimized executables.
- Used Nsight Systems 2025.3.2 with graph node tracing. Queried SQLite with 11-profile.py. The output in 11-results.txt also contains the harness and stream records. Raw traces are regenerable and remain outside Git.
- Generated variants directly from W13/W2 using 05-variants.py. Swept three binary choices with the same weights and routing in 06-bench.cu. Each sample visits all 128 physical experts twice. Alternating forward and reverse sweeps give each variant three early and three late placements.
- Ran the synthetic test by itself after model checks. The first block in 07-results.txt is authoritative. Earlier exploratory sweeps follow, including one overlapping another workload.
- Ran 09-serve.sh against loopback. The client parses only the literal prompt data from a pinned public file. It hashes streamed text separately from the throughput calculation.

### Why

W13 and W2 use the same packed layout and are linked by the precision of the intermediate. Measuring both with the quantizer preserves the tradeoff. The tensor shapes, number of routed pairs and number of weight scans matter more than a peak FLOPS number.

### What worked

- Plain 47.39 tok/s and DSpark 96.01 tok/s on the binary search fixture. The separate nine-request median was 67.16 tok/s. All returned 160 tokens. Each case repeated its hash across three calls.
- The last 127 plain graphs each had 674 nodes. The last 27 pipeline graphs each had 742 nodes. Every selected graph had 44 NVFP4 W13 calls. W13 plus W2 cost 29.19 ms per pipeline graph summed across visits.
- All 32 variant/shape combinations passed a bit comparison of the final pair partials on bank zero. The baseline 170.45 microseconds for eight expert groups was faster than direct loads at 175.04. With 32 groups the smaller tile cut 648.67 to 641.68 microseconds.

### What didn't work

- Compiling the executable with `/usr/local/cuda/bin/nvcc -arch=sm_121a -O3 -std=c++17 -diag-suppress 177 06-bench.cu -o bench` also targeted generic compute_121 on this toolkit. ptxas reported “Instruction 'cvt with .e2m1x2' not supported on .target 'sm_121'”. Explicit `-gencode arch=compute_121a,code=sm_121a` worked.
- `bash 10-checks.sh` reproduced “5-prompt plain vs DSpark greedy summary: 3/5 exact”. Disabling PDL left the same two first differences. BF16 KV produced 1/5 exact. See 10-results.txt. This was present before the experimental dispatch.
- Git first reported “Unable to create '/home/manuel/code/others/llms/lunatic-local/.git/index.lock': Read-only file system”. The approved escalation allowed ticket commits.

### What I learned

Different widths change both the routing workload and the cost of the next draft. In the HTTP run math emitted 3.31 tokens per round while prose emitted 2.37. A stable repeated hash does not establish agreement with a plain decode.

### What was tricky to build

The profiler's default summary includes repacking and warm-up. Grouping by correlation ID and counting both NVFP4 and MTP nodes isolated the actual tail of the capture. The speculative trace ended with a plain step, excluded from the 27-graph subset. Individual node durations can overlap.

### What warrants a second pair of eyes

The synthetic test checks the final float buffer for one routing bank per shape. It cannot certify all intermediate values, real distributions or captured dependency behavior. The real-model parity mismatch needs a common-prefix replay.

### What should be done in the future

Run the smaller tile through the real runner. Compare against unchanged dispatch within one binary, then evaluate the correctness issue independently.

### Code review instructions

Compare the descriptor builder in inkling2_moe_sm120.cu around 3656 with 06-bench.cu. Review the timed boundaries in perf_inkling.rs around 390 and the SQL cohort in 11-profile.py. Use the checks in 10-results.txt even if the command exits successfully.

### Technical details

Results use decimal GB/s, CUDA event times for synthetic work and wall time for generation. The stream control reads 339,738,624 bytes. The reported VRAM field derives from total minus free in runner.rs and includes other users of shared memory.

## Step 3: Test weight reuse and bound the opportunity

I built a W2 kernel for the case in which a single expert serves more than eight positions. A single warp loads a tile once and uses it in two MMA instructions. The numerical check passed, but even favorable routing produced no clear win. The target trace then showed that this case is scarce.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Benchmark a concrete new kernel and keep enough material for an intern to reproduce the reasoning.

**Inferred user intent** — Distinguish an interesting implementation from one worth maintaining.

**Commit (code)** — f4447f4, “bench(gb10): measure expert kernels, graph timing, stream rates and greedy divergence”.

### What I did

- Used 12-split.py and 13-abba.sh to switch the existing tile bit and launch dimension together. Ran four plain generations and a speculative parity check. Used 14-precision.sh to separate fixed verification and BF16 options.
- Wrote 16-pair.cu with the repository's repacked load and MMA helpers. Compared 9, 12 and 16 positions selecting the same eight experts across rotating banks. The output comparison covers every bank.
- Instrumented the disposable clone after the timing runs with 18-routing.py. Each W2 launch reported one descriptor census. Checked the final visits against the independent host width histogram in 20-count.py.
- Ran 15-tests.sh on the single-architecture build. Retested from a clean local clone of the pinned revision with just 00-sm121a.patch and the three-target list in 21-validate.sh.

### Why

The current router already combines eight positions. A second group for the same expert offers a precise opportunity for reuse. Counting those groups gives a bound before extending the new kernel to W13.

### What worked

- A-B-B-A averaged 50.03 and 50.09 tok/s. The within-pair spread was larger than the difference. The split option still produced the same failing fixture indices.
- At 16 positions W2 took 59.15 microseconds stock versus 59.34 paired. All 71,104 routed pairs in the instrumented end-to-end trace were accounted for. Only 224 of 34,007 groups were second groups.
- The clean three-architecture build passed 14 kernel, 11 MTP and 7 runner tests. This is independent of the real model fixtures.

### What didn't work

- `bash 15-tests.sh` failed at kernels_smoke.rs lines 72 and 281 with `left: "sm_121a"` and `right: "sm_120a"`. Line 142 reported “sm_86 cubin table must be embedded by default”. The three-target build satisfies the default packaging assertions while exercising the real Spark. No test was weakened.
- `bash 14-precision.sh` printed “5-prompt plain vs DSpark greedy summary: 3/5 exact” with fixed verification and “0/5 exact” with both BF16 switches. More precision alone did not resolve the discrepancy.

### What I learned

The two adjacent descriptors in production may already benefit from cache hits. Physical DRAM counters were not collected. The 0.66% share is a logical upper bound within W2 only. The measured faster setting on an isolated shape cannot substitute for an end-to-end comparison.

### What was tricky to build

The paired kernel changes the meaning of each launch coordinate. The experiment deliberately constructs only valid descriptor pairs. The stress test also times a compact production grid to distinguish avoided idle blocks from reuse. Device printf changes time, so only counts from that run are used.

### What warrants a second pair of eyes

A mixed production launch must handle unpaired groups once, preserve the original pair permutation and honor PDL. The experimental entry point is unsuitable as a direct replacement.

### What should be done in the future

Prioritize the first mismatching prediction. Revisit reuse only for measured workloads with more opportunity and evidence of redundant memory reads.

### Code review instructions

Read 16-pair.cu alongside ink2_nvfp4_w2_m8. Check bank rotation, output poisoning, the unsigned count field and the tail correction in 20-count.py. Compare 20-results.txt and 21-results.txt.

### Technical details

Variants 0, 1 and 2 of the paired test are production grid, paired warp and compact production grid. The routing trace contained 26 pipeline rounds and one final plain graph, or 1,188 NVFP4 visits. The recorded tests ran serially. No separate sanitizer claim is implied by test names.

## Step 4: Reconstruct the experimental record and repeat in release

I assembled a separate scientific logbook so every number has an identifiable control and saved evidence. The original release build completed after 16 minutes 11 seconds. I ran the release harness and the same HTTP protocol with and without drafting. The latter control showed different rendered text across modes on every case.

### Prompt Context

**User prompt (verbatim)**

> write up each step and experiment and results in a doc in the ticket, in case you haven't, so we can retrace things precisely, get exact numbers, etc...

> retroactively if necessary

> no need to upload to remarkable, keep it a running frequently  updated document, basically a more scientific version of the diary

**Assistant interpretation** — Keep a dated experiment record in the ticket and update it during the work. Cancel the upload.

**Inferred user intent** — Future engineers can repeat a measurement and review how strongly it supports a conclusion.

**Commit (code)** — cd41ae0, “bench(gb10): test paired W2 against real routing counts and validate device builds”.

### What I did

- Recovered raw routing counts, timed samples, CLI output and stream hashes. Recorded model and release binary fingerprints retrospectively.
- Wrote E01–E12 from the preserved outputs. Appended E13 after the release CLI and DSpark service finished, then E14 after the plain HTTP control.
- Ran `python3 scripts/26-audit.py` from the ticket. Removed the upload task using docmgr before delivery.

### Why

Profiling changes graph costs. The two Rust profiles also had different warm-up schedules. Each run needs its own denominator and its own statement about output identity.

### What worked

The release benchmark delivered 48.74 plain and 99.27 speculative tok/s for tg128. Matched HTTP medians were 48.91457763095487 and 68.75674973716765. The offline audit reproduced the medians, hashes' equality relationships, 32 sweep cells, nine W2 medians, the routing table and suite summaries.

### What didn't work

The release `--verify-parity` result was still “5-prompt plain vs DSpark greedy summary: 3/5 exact”. No HTTP case matched between draft and plain, although repetitions within each mode matched. The prose hash also differed across the two DSpark process profiles. The harness did not record token vectors for retrospective localization.

### What I learned

The matching HTTP control is necessary. The rates alone would overstate the case for a deployable exact decoder. The measured evidence justifies prioritizing a controlled same-prefix diagnostic.

### What was tricky to build

The historical script was run from the parent directory of a throwaway clone. The replay instructions distinguish the native CLI from the CUDA-only benchmark, and the precise point at which the source is instrumented. All experimental edits are reproducible from scripts. No production source changed in the shared checkout.

### What warrants a second pair of eyes

The two HTTP modes ran sequentially in separate processes. Compare the hashes and generation schedules before attributing any difference to a single numerical operation. No clock frequency lock or power policy was imposed.

### What should be done in the future

Append new experiments with their own result file. The highest priority is a token and activation trace for the second TLS prediction. Keep the existing findings visible when adding corrections.

### Code review instructions

Read E13 and E14 together. Compare 23-results.txt and 25-results.txt. Run the offline audit, then review the data boundary of every experiment before reproducing it on another host.

### Technical details

The pinned reference client was used only as a source of prompt literals. Model weights, build outputs and profiler databases are outside version control. The loopback server was started under tmux and the launch script terminated it on exit. No reMarkable upload was attempted.

## Step 5: Compare observed rounds with startup costs

The new project report needs to explain why the decode rates differ. I used the existing per-request logs to test a prediction of the width policy. Verification time exceeded the sum of the calibration estimates even on both requests without a plain tail.

### Prompt Context

**User prompt (verbatim):**

> ok, this is great information.  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation:** Connect the measurements and optimization history in a self-contained article.

**Inferred user intent:** Preserve an explanation that a later engineer can check against code and data.

### What I did

- Reviewed the existing Inkling project reports and textbook in the vault. Verified that local main and remote main agreed at `17d17d2`. Left two unrelated paths under Research untouched.
- Compared `runner.rs` with `23-results.txt` and `25-results.txt`. Added `27-report.py`, two figures and E16. Rechecked the three public benchmark reports and the NVIDIA hardware specifications.

### Why

The selected width determines the number of targets checked. The cost model can be checked in aggregate using logged histograms without new inference runs.

### What worked

- The YAML and Matplotlib probes succeeded. `python3 scripts/26-audit.py` passed. The four counts reconcile, including the plain tails.
- Recomputing the figures with `MPLCONFIGDIR=/tmp/gb10-mpl python3 scripts/27-report.py` reproduced `27-results.txt`. The two no-tail totals exceeded the startup estimates by 13.22% and 5.56%.

### What didn't work

The first `MPLCONFIGDIR=/tmp/gb10-mpl python3 "$D/scripts/27-report.py"` raised `AssertionError` on `assert [p[0] for p in points] == [8,16,32,64]`. I had parsed all three sweeps. Matched the clean 32 cells selected in E05 and the existing audit. `docmgr status --summary-only` also resolved a sibling ticket tree. Used an explicit checkout-local `--root` for all ticket edits.

### What I learned

A model can underestimate absolute time while ranking choices correctly. An intervention still needs a policy experiment.

### What was tricky to build

The warm-up also produces a 160-token log line. The client uses a separate request before the nine measurements. Excluding it and checking repeat counts prevents a one-case shift.

### What warrants a second pair of eyes

Check the timer boundary at the fallback branch and the two warm-up launches per synchronization before interpreting the gap.

### What should be done in the future

Record timings by width for a common prefix. Preserve the distinction between observed policy costs and costs under policies that were never run.

### Code review instructions

Run both offline scripts and compare E16 to the histogram and counters in `23-results.txt`. Review both images at native resolution.

### Technical details

The figures use the release medians and the clean synthetic measurements separately. No live hardware benchmark or production edit was needed for this analysis.

## Step 6: Publish the project report and verify the vault revision

I connected the implementation and trace data in a single textbook-style report. The vault copy contains the full explanation, three diagrams and two locally embedded figures. It links back to the experimental record without requiring it for the argument.

### Prompt Context

**User prompt (verbatim):** See Step 5. The user also asked “are we already running lunaroute inference?”, “so it just worked out of the box?” and “ok, and what are we working on now?”

**Assistant interpretation:** Explain the port and live process status while completing publication.

**Inferred user intent:** Distinguish an experimental working build from an installed service and retain a technical account in the project vault.

**Commit (code):** `84a1a77` — research(gb10): compare startup estimates to observed verification times and plot results.

### What I did

- Created `analysis/02-how-lunatic-local-runs-inkling-on-dgx-spark.md` with `docmgr doc add`, related its implementation and evidence, and updated the ticket index.
- Traced the currently named fused recurrent kernel, the additive shortlist bonus, the difference between two printed means, and the calculation of expert group counts. Reviewed the completed text for unexplained terms and rounding.
- Ran `ps -C lunatic-local -C perf_inkling -o pid,etime,comm` over SSH. Neither process was running. Left the service stopped.
- Created `Projects/2026/12/13/PROJECT REPORT - GB10-001 - How lunatic-local runs Inkling on DGX Spark.md` in go-go-parc. Staged only that note and its two charts. Used `git push origin main` and `git ls-remote origin refs/heads/main`.

### Why

The existing November reports are project notes. This report follows their dated Projects layout, includes a worked verification example and keeps the local measurements distinct from published results.

### What worked

The remote returned `ddd19a10a70fe932517319aae9f058b2d8c2c886`. A separate compiler report reached main during writing. The parent of the GB10 commit is `e4bf727` and the one-commit diff has exactly three paths. Both unrelated untracked paths stayed outside this commit.

Pandoc parsed 19 tables, 16 fenced blocks, 15 numbered sections and both embedded figures. Checked two wiki targets, 24 local references, 44 source links and five commit or tree references. Verified the article bodies match after adapting the two image paths. The three Mermaid renders had 11, 10 and 8 nodes.

### What didn't work

The default Playwright Chromium executable was absent. A `p.chromium.launch(executable_path='/opt/google/chrome/chrome')` probe did not produce output and was interrupted (exit 130). A local Chromium headless shell rendered a two-node probe and then every diagram with the Mermaid bundle from md-view. The Obsidian desktop UI was not exercised.

### What I learned

Two superficially conflicting rates reconcile once the final plain step is explicitly included or excluded. A warm-up estimate can also understate total time without proving the estimated width ordering is wrong.

### What was tricky to build

The article distinguishes three different 128-token observations. The profiled run had 27 rounds, the routing run had 26 rounds with 175 proposals and the release run had 26 with 180. The worked example identifies the different IDs consumed and emitted in one round.

### What warrants a second pair of eyes

Source-code links refer to the pinned upstream checkout. Local evidence links need the research checkout at the documented path. The benchmark report makes no greedy equivalence claim.

### What should be done in the future

Start with the first target prediction after prefill on the TLS fixture. Do not infer per-width costs from E16's aggregate totals.

### Code review instructions

Inspect `git show --stat ddd19a1` in go-go-parc and the E16 calculation in this checkout. Run `python3 scripts/26-audit.py` from the ticket and compare the output of `scripts/27-report.py` with `scripts/27-results.txt`.

### Technical details

The vault note is 89,863 bytes. Its file links point to the local evidence. Both PNG charts were compared byte-for-byte to the source files. No service deployment, reMarkable transfer or push to the inference repository was made.

## Step 7: Reconcile the completed study with ticket status

All six tasks were complete and the report was already in the vault. The ticket still appeared active in the broader review.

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

**Assistant interpretation** — Keep the original evidence intact while making the current state discoverable.

**Inferred user intent** — Allow a later reader to distinguish the original survey from work that subsequently changed the inference engine.

### What I did

I checked the task list and `docmgr doctor`, resolved the original vault commit to `ddd19a10a70fe932517319aae9f058b2d8c2c886` and checked that it is an ancestor of the vault's `origin/main`. I closed the legacy ticket.

### Why

The engineering work continued in GB10-002 and the feature tickets. This study remains the pinned historical starting point.

### What worked

All six tasks were checked. Doctor passed. The original report is already present in the published history.

### What didn't work

Status had stayed active after publication. Correcting the metadata required no rerun of the hardware experiments.

### What I learned

The performance estimates here predate exact multi-row verification, DFlash2 and current release tests. The original measurements must retain their original labels.

### What was tricky to build

The first survey and later native results use some shared prompts but different output checks. The follow-up running record links both.

### What warrants a second pair of eyes

Check E13–E16 when comparing raw speed to the matched controls in GB10-004 and GB10-005.

### What should be done in the future

Use GB10-002 for the Inkling implementation record and GB10-011 for the multi-model evaluation.

### Code review instructions

Read the final evidence links in Step 6. Inspect the status change and follow the parent changelog.

### Technical details

The ancestry check was `git merge-base --is-ancestor ddd19a1 origin/main` in go-go-parc. No measurements or published files changed.
