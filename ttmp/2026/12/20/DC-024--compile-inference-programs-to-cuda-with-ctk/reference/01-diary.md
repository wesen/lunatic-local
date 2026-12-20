---
Title: Diary
Ticket: DC-024
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "CTK lowering, CUDA runtime integration, graph ownership, Spark qualification and vault publication."
LastUpdated: 2026-12-20T15:45:22.051750591-05:00
WhatFor: "Keep the integration assumptions and the exact limits of the measurements visible."
WhenToUse: "Read alongside the design before changing the GPU runner."
---

# Diary

## Step 1. Establish where compilation ends today

I followed the compiler output from the typed source to the target draw. A host program can request an edit to a token by ID, but the first code to inspect an entire row of scores is a CUDA kernel. I chose a pure per-score operation to demonstrate real device code generation without changing the model or its sampler.

### Prompt Context

**User prompt (verbatim)**

> Yes, can you create a docmgr ticket for that, and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.

**Assistant interpretation** — Design the CTK GPU backend discussed after tracing the existing CUDA dispatch. Deliver the guide, leaving engine work open.

**Inferred user intent** — Give the next developer a concrete starting point for programmable GPU inference and a readable offline copy.

### What I did

- Located the repository at `476d622a5e399d61cb0d2d351315c650e4de4f38` and the toolkit at `77ed3c7d9e241c78129c1a7efa9f8ce2c9ae08b4`. Existing untracked GB10 directories predate this ticket.
- `docmgr status --summary-only` selected a sibling project. `docmgr status --root "$PWD/ttmp" --summary-only` identified the 23 prior decoding tickets. Created DC-024 in that root and used exact paths for task operations.
- Read the language and SDK guides, both CTK compilation paths, the Rust loader and catalog, Qwen4 call sites, programmed sampling kernel, runtime and graph cache. Checked DC-010's measured delay and DC-013's qualification limits.

### Why

A general device scheduler would need evidence of exposed waiting time. A function of the actual logit is already useful as a capability test. The existing host hook cannot read that value.

### What worked

The pinned Node compiler tests passed 9 cases with `node tools/decoding-compiler/inference.test.mjs`. The two filtered commands below each passed 3 tests. The mode graph run printed existing unused-code warnings in `cpu_lane`.

```sh
cargo test --offline --locked -p inference-programs --lib catalog::tests
cargo test --offline --locked -p cuda --lib mode_graphs::tests
```

### What didn't work

- `cat ttmp/vocabulary.yaml` reported `cat: ttmp/vocabulary.yaml: No such file or directory`. The local documents use shared vocabulary. Used the same topics as DC-010.
- `nvcc --version` locally gave `zsh:1: command not found: nvcc`. The first sandboxed `ssh -o BatchMode=yes -o ConnectTimeout=5 bling` hardware query returned `ssh: Could not resolve hostname bling: Name or service not known`. The approved network retry reached the GB10. Its login shell also reported `bash: line 1: nvcc: command not found`. The shared library listing showed `libnvrtc.so.13`. This experiment does not rebuild the engine.
- A shell glob for `crates/serve/src/*infer*` reported `zsh:1: no matches found: crates/serve/src/*infer*`. Searching the tree located `http/inference.rs`. A stale path variable in a read-only inspection also yielded `zsh:1: no matches found: async(n,s)=`. Re-read the guide by its explicit path.

### What I learned

The runner already has a context-bound module wrapper and a two-configuration graph cache. The latter currently distinguishes sampling heads but has no way to distinguish functions generated for two different logit maps.

### What was tricky to build

The first prompt draw, ordinary loop and speculative path enter the sampling head differently. The program-presence test also controls whether the greedy branch bypasses that head. Following only verification would miss two paths.

### What warrants a second pair of eyes

Review graph ownership across eviction, prompt reuse after a mode change, and the ordering of grammar masks relative to clipping.

### What should be done in the future

Use a controlled, same-shape comparison before making any performance or output-equivalence claim.

### Code review instructions

Start with `generate_inner` and `generate_pinned` in `crates/cuda/src/qwen4_runner.rs`. Follow `launch_sampled_head` into `sample_rows_f32<true>` and inspect `ModeGraphs::select`.

### Technical details

`Program::run` uses f64 registers. The GPU receives f32 plans plus mapped masks. A new typed score map needs explicit f32 semantics, including literal encoding, independent from the scalar interpreter.

## Step 2. Run a bounded compiler experiment

I built two CTK modules for the same score expression with different multipliers. The Spark compiled them through NVRTC and launched A, B and A with fresh input each time. A's second launch used the cached function. The model server was not involved.

### Prompt Context

**User prompt** — See Step 1. **Assistant interpretation** — Verify the design's most important dependency. **Inferred user intent** — Distinguish a usable compiler route from a hypothetical API.

### What I did

- Probed `tk.ir` and `tk.lower` with Node v24.18.0. A one-operation module produced `[0.5]`. An empty CUDA kernel compiled with NVRTC 13.0 for `sm_121` and produced a 5,016-byte cubin.
- Used [the CTK fixture](../scripts/01-lower.mjs) and [the Python driver](../scripts/02-spark.py). The exact commands are in the guide. The saved [JSON lines](../scripts/03-spark.jsonl) contain the operation bits, measurements and representative outputs.
- Ran `cargo check --offline` with a temporary package under this ticket against `cudarc =0.19.10`, features `driver,dynamic-loading,cuda-13000,std,nvrtc`, defaults off. Type-checked references to `result::{create_program,compile_program::<String>,destroy_program,get_program_log}` and `sys::{nvrtcVersion,nvrtcGetCUBINSize,nvrtcGetCUBIN,is_culib_present}` with Cargo 1.88.0. The temporary package was scoped to that check. No workspace manifest changed.

### Why

A source-level experiment alone would miss architecture targeting, symbol lookup, argument layout and reuse. An isolated launch exercises all four without submitting a live model request.

### What worked

The NVIDIA GB10 reported compute capability 12.1 and driver 580.178.04. All 514 score words and the guard matched on every launch. Two 5,608-byte cubins took 60,379 and 18,479 microseconds to produce. The corresponding module load and lookup times were 77 and 81 microseconds.

### What didn't work

No compilation or launch errors in the probe. The measurements cannot estimate inference latency, Rust integration cost, graph replay or the steady-state distribution of compile times.

### What I learned

An actual architecture target yields an image the engine's existing cubin loader can accept. Reusing A requires no second compilation in the isolated process. The Rust feature probe establishes binding availability at compile time only.

### What was tricky to build

Two equal-sized binaries export the same name. Keying by either would confuse their behavior. This experiment keys by exact generated source and compares against an independent fixed expected formula. The guide uses validated operations as the persistent identity within one runner.

### What warrants a second pair of eyes

Test a captured graph with distinct functions under the same launch dimensions and inspect module retirement after cancellation. A direct launch cannot establish either property.

### What should be done in the future

Implement the open [tasks](../tasks.md) in order. Preserve the measured fixtures as a starting point.

### Code review instructions

Inspect the generated Python before running it. Only the committed, fixed examples are intended inputs. The program uses a private stream, one allocation with a guard, and releases its own module and context references.

### Technical details

Host elapsed time covers creation through destruction of the NVRTC program, including cubin extraction. The next interval covers module load and symbol lookup. Context initialization, source construction, launch and synchronization lie outside these intervals.

## Step 3. Review and deliver the guide

I reviewed the first draft from the perspective of an intern who has the document and a source checkout. The second pass added the actual per-element CUDA arithmetic, clarified that the grammar combination is a kernel test, corrected the ordering of device completion and host readback, and connected the SDK to workbench publication and revision checks.

### Prompt Context

**User prompt** — See Step 1. **Assistant interpretation** — Deliver the guide in the ticket and on reMarkable. **Inferred user intent** — Enable both repository navigation and offline reading.

### Evidence and commits

- [Review notes](../various/01-guide-review.txt) precede the edits. Rechecked the diagrams against the revised control flow, the CTK-generated operation list against the JSON sample, the Python example syntax, local links and the measured values against the saved receipt.
- `docmgr doctor --root "$PWD/ttmp" --ticket DC-024 --stale-after 30 --fail-on warning` reported all checks passed.
- The bundle contained the design guide with a depth-two table of contents. The upload result was `OK: uploaded DC-024 From CTK to GPU Code for Qwen4 Inference.pdf -> /ai/2026/12/20/DC-024`.

### Noteworthy decisions or failures

The receipt establishes cloud delivery. The physical device's local synchronization was not observed.

The initial `git add -- ttmp/2026/12/20/DC-024--compile-inference-programs-to-cuda-with-ctk` reported `fatal: Unable to create '/home/manuel/code/others/llms/lunatic-local/.git/index.lock': Read-only file system`. The same scoped staging command succeeded with the approved Git permission. The staged list contained only DC-024 files.

### Remaining requirements and next action

Implementation tasks 7cxk, 5qlx, 7oco and p7jd remain open. Start with the typed contract and its Rust admission fixture. There are no changes to the inference engine in this ticket checkpoint.


## Step 4. Implement the typed transform and verify catalog admission

I started at `6cbef3f` with the isolated probe from Step 2. The task now includes the engine. I kept model testing separate from the existing Spark workbench by creating a private build directory alongside the model directories.

### Prompt Context

**User prompt (verbatim)**

> Alright, implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> When done,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and measure DC-024, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

Added `logit.mjs`, extended the existing parser, emitted the shared logits.json fixture, and added `LogitMap` to checked handlers. Checked the Rust wire representation, mode conflicts, per-request pins and catalog-only admission. Probed the Spark toolchain and built the baseline in tmux.

### Why

A checked chain of multiplications and clamps can represent these maps without accepting source text or arbitrary user memory access. Keeping the device code outside the f64 scalar interpreter preserves f32 operand bits.

### What worked

Node v24.18.0 passed 11 typed tests and all three compiler test files. `cargo test --locked --offline -p inference-programs --quiet` passed 28 tests with Unix sockets allowed. The unmodified release runner built on GB10 with CUDA 13 and Cargo 1.100.0.

### What didn't work

`cargo build --offline --release --locked --no-default-features --features cuda,cuda/nvrtc -p lunatic-local --bin lunatic-local` reported “package `lunatic-local` depends on `cuda` with feature `nvrtc` but `cuda` does not have that feature.” I used `--features cuda` for the baseline. The dependency feature belongs inside the CUDA crate. The first Rust test build gave `error[E0502]: cannot borrow `handlers` as immutable because it is also borrowed as mutable`. Computing the bundle flag before the loop fixed it. The activation socket test failed with `Operation not permitted (os error 1)` in the sandbox and passed in the approved retry.

### What I learned

Source locations survive CTK lowering. JSON.stringify on float values conflates +0 and -0, so the specialization cache also keys f32 parameters by bits.

### What was tricky to build

A bundle must retain the GPU expression while executing ordinary observers. Each checked file stores an immutable map shared with its instruction array. Generic observation cannot execute device instructions.

### What warrants a second pair of eyes

Review the two-sided instruction budget, especially the last legal instruction. Check the bound fields on definitions submitted directly to the catalog.

### What should be done in the future

Enable NVRTC in the existing CUDA feature and test the driver ABI before modifying generation.

### Code review instructions

Run `node tools/decoding-compiler/inference.test.mjs` and the Rust test command above. Inspect the two parameter bindings in `programs/logits.inference` and their numerical encodings in `crates/inference-programs/tests/logits.json`.

### Technical details

The probe model uses multiplier 0.5 or 0.25, then clamps to [-2,2]. The fixture compares the complete serialized deployment. The Rust tests consume the same file. No CUDA library is needed for admission.


## Step 5. Compile and launch an actual cubin

After the language checkpoint `bdcbcff`, I enabled cudarc's NVRTC bindings in the CUDA feature. The emitter writes one statement per checked operation and supplies the argument layout and bounds check. The function is loaded with the same `Module` wrapper the engine uses for its offline kernels.

### Prompt Context

**User prompt** — See Step 4.

**Assistant interpretation** — Implement and measure DC-024, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

Built the release binary in a separate tmux session on bling. Extracted the driver launch body into `Kernels::launch_function` so static and generated kernels use the same launch configuration. Added Rust GPU checks under `logit_jit/tests.rs`.

### Why

A kernel must take the existing by-value parameter block. An engine-owned template fixes indexing, options and entry name. The wire representation cannot supply executable source. The compile log uses a numbered pseudo-file for operations.

### What worked

`cargo test --offline --locked --release -p cuda --features cuda --lib logit_jit -- --include-ignored --nocapture` passed 2 tests on GB10 with NVRTC 13.0. All 198,144 score words and both guards agreed for direct and captured A, B, A. The precomputed control, direct and graphed programmed sampler returned IDs [3,1,0,3] and error words [0,0,1,0]. The third row deliberately has empty support.

### What didn't work

The first device test reported `map_logit.cu(3): error: identifier "__builtin_offsetof" is undefined`. A separate NVRTC probe returned `catastrophic error: could not open source file "stddef.h" (no directories in search list)`. Size and alignment assertions compiled. Rust checks the offsets, and the ordered fields exhaust all 16 bytes. The Spark also lacked rg (`bash: line 1: rg: command not found`). I used grep there. `target/release/lunatic-local info ../q4 --ctx 4096 --slots 1` reported `Error: No such device (os error 19)` on the HF directory as in DC-023. The Spark reported 91 GiB available before our test, and DC-020 used this exact model and context.

### What I learned

A CUDA-enabled Rust build only checks the embedded string as Rust data. The NVRTC test is necessary even when the release build passes.

### What was tricky to build

The sample kernel mutates its input. Each launch restores the input and the grammar error header. The test compares the same sampler against independently computed transformed scores.

### What warrants a second pair of eyes

The dynamically loaded NVRTC library and module must outlive their users. Check the error log and make sure the compiler's opaque program is destroyed before its source is dropped.

### What should be done in the future

Bind the kernel at the mode configuration boundary and test retirement.

### Code review instructions

Run the command above in a CUDA checkout on the Spark. Inspect `params.rs` for layout and `runtime.rs` for context checks.

### Technical details

The score fixture covers widths 1, 2, 4, 8, 12 and 16 with 255, 256 and 257 columns. Inputs include signed zero, FP32 subnormals and maximum finite values. Timing fields become live in the next checkpoint.


## Step 6. Bind code and CUDA graphs to the same execution configuration

Starting with `a6b40e0` I moved from a synthetic buffer to the actual Qwen4 target head. The execution configuration now owns the compiled module for as long as any of its graphs can call it.

### Prompt Context

**User prompt** — See Step 4.

**Assistant interpretation** — Implement and measure DC-024, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

- Extended `ModeGraphs` with a typed kernel owner and a fallible compiler closure. Equality uses the ordered map operations together with the route and activation configuration.
- Added per-request map statistics and updated the programmed predicate, first-token draw, ordinary decode and verification completion paths.
- Built the release binary in the isolated DC-024 Spark checkout and repeated the CUDA tests.

### Why

A graph records a particular function and argument layout. An identical shape can refer to different arithmetic. Publication revision is important to the caller but would invalidate an executable when the same code is republished.

### What worked

Four graph policy tests passed locally, including graph destruction before code release. The integrated release binary built on bling. Both device tests passed again. The exact fixture checked 198,144 words.

### What didn't work

An initial full-file edit of `qwen4_runner.rs` failed with `Argument list too long (os error 7)` before changing the file. I applied focused patches to the runner.

### What I learned

A one-row draw ends at `program_token`. DFlash verification completes outside the graph capture closure. Updating the counters at these two fences records actual work including replays.

### What was tricky to build

The activation and route bindings have to be resolved first. The new error path also finishes activation binding and synchronizes the stream. The optional map has to turn on the programmed head even for a greedy request without a host sampler hook.

### What warrants a second pair of eyes

Inspect the field order of `Entry` and the graph owner in `Qwen4Cuda`. The function must outlive all executable graphs. Check that routes and activations cannot switch between a graph lookup and launch.

### What should be done in the future

Exercise these lifetimes with real publications, a disconnect and redispatch, then measure warm execution independently of compilation.

### Code review instructions

Read `crates/cuda/src/mode_graphs.rs`, then `bind_execution`, `launch_sampled_head` and both calls to `completed_head` in `qwen4_runner.rs`. Run `cargo test --locked --offline -p cuda --lib mode_graphs::tests`.

### Technical details

The server was built with `cargo build --release --offline --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local`. The selected and previous entries share the existing runner context. Map hits report zero compile and load time. Captured variants remain request-local while the capture, replay and eviction counters accumulate.


## Step 7. Qualify direct execution, graph replay and changes during active inference

I used the integrated runner from `f5bb1db`, instrumented graph setup and separated compilation, projected rows and output arrival. I kept the existing workbench service running. A private server on bling loopback served only the qualification client. Each run stopped its own server and removed its temporary access file.

### Prompt Context

**User prompt** — See Step 4.

**Assistant interpretation** — Implement and measure DC-024, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

- Compiled `04-live.inference` to `05-live.json`. The source fixes width four when available and emits delivery IDs and round observations. It includes a programmed control that writes back the same temperature.
- Added isolated CUDA event timing, a simulated unavailable-library check and capture/instantiate and upload/synchronize counters. Rebuilt the CLI and ran the three Rust CUDA tests with one test thread.
- Used `06-live.py` in remote tmux to run the graph sequence and then the same sequence with `Q4_NO_GRAPH=1`. Retrieved the two JSONL files and a filtered device log. Wrote `07-compare.py` to recalculate timing and enforce trace and cache invariants.
- Added a Relay catalog test of changing only the Half factor, included clamp in the editor, and wrote operator documentation. Compiled the documentation example directly through `inference.mjs`.

### Why

Live text can agree even when a transform is wrong. The tests distinguish a publication, a loaded function, a captured graph, the physical target rows and the tokens that reach the caller. Repeating an unclamped positive scale gives a same-output cost comparison. The clamp fixture measures different work.

### What worked

The Spark reported GB10 and driver 580.178.04. All three CUDA tests passed. All 73 direct/graph pairs matched IDs, round positions, widths, acceptance, deliveries, usage, finish reasons and map counters. The two deliberate disconnects each logged `gen=1 ... gone=1`. Both queued Switch@20 calls completed on Pinned@19 after removal. Switch@22 used the new code. Switch@24 reused it under a new revision.

The local Node compiler suite passed all 15 tests, the host CUDA and inference-program suites passed, and `pnpm exec tsc --noEmit` and all 13 workbench tests passed. The workbench test uses a simulated HTTP catalog boundary. The live server test uses the Python client.

### What didn't work

- My first comparison of the retired map against a zero multiplier failed at `assert before != after`. Both outputs were eight zeros. The receipt identified different revisions and launches. I kept the flat test but selected an unclamped half multiplier for replacement. Both runs now distinguish the old and new output.
- The first offline accounting assertion failed for `tail`. A 4,092-token prompt leaves room for three ordinary draws and zero verification rounds. I counted all delivered singletons outside the rounds. The production counters already recorded three heads and three rows.
- The workbench isolation test initially failed with `bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted` inside the sandbox. A permitted retry ran the same suite successfully.

### What I learned

On the first graph request the module cost 26,850 µs to compile and 89 µs to load. The verification graph cost another 1,921 µs to capture and instantiate and 336 µs through upload synchronization. Returning to Half after Quarter required none of those steps. Graph replay and direct execution matched on all 198,144 score comparisons in aggregate, with both buffer guards intact.

### What was tricky to build

Each paired panel primed the relevant two configurations, then alternated AB and BA three times each. The 32-token budget follows the DC-020 fixture. Its observed 43-token prompt was entirely cached for every timed call. The shape-matched scale panel had a median paired service difference of +207.5 µs, range −652 to +1,097 µs. A clamp changed the generated IDs and required twelve rounds instead of eight. The median +78,039 µs there is not an isolated kernel cost.

### What warrants a second pair of eyes

Review the synthetic sampler's empty-support row, ordinary tail accounting, the time bases for token events and GPU measurements, and the data provenance in `08-device.txt`. The missing-library unit test injects the absence result. The Spark had NVRTC installed. No library was removed.

### What should be done in the future

Use a larger prompt set before drawing conclusions about speed or output quality. The current data establish correct switching and quantify a specific deployment cost. The existing live workbench server was not redeployed.

### Code review instructions

From the root run `python3 ttmp/2026/12/20/DC-024--compile-inference-programs-to-cuda-with-ctk/scripts/07-compare.py`. Use the index for the release build and device command. Review `crates/cuda/src/logit_jit/tests.rs` and `tools/decoding-compiler/INFERENCE.md` alongside the receipts.

### Technical details

The fixed-input map changes 3.0 to 1.5. I copied the original data before each event pair and checked the first result after each series. The measured graph medians at 1, 4, 8, 12 and 16 rows were 4.064, 8.576, 14.336, 29.632 and 55.424 µs. The series record 31 samples after warmup for a central observation and two equal halves. Full trace data use synthetic prompts. No bearer value or weights were saved.

### Qualification follow-up

I rechecked the step 6 description against the tests after `15303ff`. The Rust GPU test had deliberately failed an NVRTC input, but the cache test had exercised only successful compilations and eviction. I corrected that earlier description and injected a failed compilation of C while A and B were resident. The assertions check the returned message, zero evictions, no releases and continued access to the selected graph. The first check gave `E0282` on the marker field because its type was inferred later in the test. An explicit `ModeGraphs::<Marker, Marker>` resolved it. All four graph tests and the formatting check passed. The change affects only host tests.


## Step 8. Publish the technical report and verify the vault revision

I finished with the project report [Compiling inference programs to CUDA with CTK](https://github.com/go-go-golems/go-go-parc/blob/68e2e5f4bc78ceac26ee4a3186a888eca090fc62/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-024%20-%20Compiling%20inference%20programs%20to%20CUDA%20with%20CTK.md). The implementation revision is `e63eff8`. The vault commit is `68e2e5f`.

### Prompt Context

**User prompt** — See Step 4.

**Assistant interpretation** — Implement and measure DC-024, then publish the project report.

**Inferred user intent** — Make the compiler path usable in inference and preserve evidence for future work.

### What I did

- Wrote the report in `Projects/2026/12/20/PROJECT REPORT - DC-024 - Compiling inference programs to CUDA with CTK.md`. It follows the exact instruction bits, device argument layout, sample order, graph lifetime, revision experiment and timing results.
- Rechecked the first draft for unexplained terms, missing distinctions between worker and client time, and ambiguity between graph and function reuse. Defined CTK, NVRTC, verification and CUDA graphs at first use and explained how the 43-token prefix was cached independently of the score map.
- Verified the report before staging the single new Markdown file. Committed, pushed and compared the published branch with the local vault commit.

### Why

A developer following the IR needs to know both where CUDA is generated and where a compiled function is actually inserted. The timing analysis needs to disclose the changed generation and additional verification rounds before attributing a cost to the device pass.

### What worked

Both source examples compiled. The Half and Quarter document matched the shared Rust fixture. The metadata, four wiki links, ten fenced blocks, table structure, code syntax for Python and shell, revision references, setup times and throughput checks passed. The SHA returned by `git ls-remote origin refs/heads/main` matched `68e2e5f4bc78ceac26ee4a3186a888eca090fc62`.

### What didn't work

The first prose formula check included a shell variable (`$s`) as a math delimiter. A quoting error in the first correction then caused a syntax error in the temporary check. I excluded fenced code from the delimiter count and reran the full validation. The article itself did not need a math change. The earlier staging check also caught trailing blank lines in three ticket fixtures. I removed them and confirmed a byte-for-byte recompilation of the JSON.

### What I learned

The most informative paired result combines a small scale-only delta with a large behavioral change from clipping. The publication identifies that difference and retains the direct-mode range as a separate observation.

### What was tricky to build

The report distinguishes the SDK live exercise from the Relay catalog regression test and the simulated library-absence result from the real Spark compiler diagnostic.

### What warrants a second pair of eyes

Check that the measured counts remain tied to this prompt, checkpoint and launch shapes. The note includes configuration digests and does not claim whole-model file identity or a measured throughput improvement.

### What should be done in the future

Evaluate any future fusion experiment with a fixed transform before trying it on a wider collection of prompts. Keep evaluation separate from changes to the existing workbench service.

### Code review instructions

Read the implementation commits `bdcbcff`, `a6b40e0`, `f5bb1db`, `15303ff` and `e63eff8` in order. Run the offline comparison from the ticket index and inspect the linked report.

### Technical details

The source repository stays on `research/decoding-compiler` with local commits. Only the requested vault branch was published. Unrelated files in the vault's Research directory and earlier untracked ticket folders were left untouched.
