---
Title: Diary
Ticket: DC-016
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_activation.cu
      Note: Activation reductions and bounded operations
    - Path: repo://crates/cuda/src/qwen4_runner/activation.rs
      Note: Bindings and graph invalidation
    - Path: repo://crates/inference-programs/src/activation.rs
      Note: Operator policy and plan
    - Path: repo://ttmp/2026/12/19/DC-016--gpu-activation-probes-and-model-interventions/scripts/01-compare.py
      Note: Matched graph and direct reduction
    - Path: repo://ttmp/2026/12/19/DC-016--gpu-activation-probes-and-model-interventions/scripts/03-live.py
      Note: HTTP cache and revision check
ExternalSources: []
Summary: Implementation and validation history.
LastUpdated: 2026-12-19T22:52:54.911973406-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Map GPU probe sites and interventions

Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-016 intern guide and deliver it to reMarkable.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I checked the graph, route and activation paths. The guide identifies concrete buffers, their element types, measurement operations and intervention invariants.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

The archived routing comparator reproduced 13 graph/direct scenarios with eight routing samples and zero reported errors. This exercises the infrastructure only. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

The same argument name can denote ordinary BF16 values or FP32 partials in separate kernels. Inferring the data type from the name would corrupt the reduction.

### What I learned

Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Define read-only activation summaries and explicit intervention capabilities with shape and resource bounds

### What warrants a second pair of eyes

Review lifetimes of graph-captured buffers and identity of all cached state after a model edit.

### What should be done in the future

Implement and measure the read-only reduction first, then run zero, perturbation and restore controls.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-gpu-activation-probes-and-model-interventions.md). Cross-check its worked example against the files in RelatedFiles. Review lifetimes of graph-captured buffers and identity of all cached state after a model edit.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-016 GPU activation probes and model interventions.pdf -> /ai/2026/12/19/DC-016
```

## Step 2: Trace ownership of target activations

I mapped the four intervention points into the active Qwen4 implementation. The target already distinguishes the packed single-row path from grouped prefill and resolves routing before projected contributions are merged. A selective experiment can retain the existing router and change one contribution in place.

### Prompt Context

**User prompt (verbatim)**

> ok, impement the remaining tickets, use subagents if appropriate, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Build DC-016 in the shared checkout and coordinate the Spark validation with the agent managing the implementation sequence.

**Inferred user intent** — Inspect real model internals and test deliberate changes with controls capable of detecting a stale edit.

**Commit (code)** — Pending implementation.

### What I did

- Read the ticket guide and inspected `forward_body`, `launch_moe_and_shexp`, `bind_routes`, `begin_prompt` and `Session::begin`.
- Confirmed the existing kernel interface uses a struct by value and exports an unmangled function via `LF_KERNEL`.
- Inspected the private Unix socket's attach, replacement and detach operations. The registry already pins program revisions through an immutable reference per request.

### Why

A scalar program cannot safely supply tensor addresses. A typed operator descriptor can select a validated site while the runner supplies its address, stride, width and phase. Attaching the descriptor through the existing registry preserves request ordering.

### What worked

The QSA branches join before `qw.o_proj`. The shared and routed outputs are both available immediately after `launch_moe_and_shexp`. These sites cover dense attention, split attention and both routed dispatch paths.

### What didn't work

`cargo test --offline --locked -p inference-programs --lib -- --list` reported `error[E0583]: file not found for module application`. The concurrent DC-015 agent had just added the module declaration. I left that work intact and proceeded with the device ABI while the implementation was in progress.

### What I learned

The same pointer field called `blk_out` addresses two different types in the residual combines. The ordinary projection is BF16. The weighted routed partials are FP32. Single-row packed selection still publishes eight IDs in token order.

### What was tricky to build

The phase cannot be inferred from row count. A one-row prompt tail and one ordinary token have the same shape. The call site must explicitly distinguish the two.

### What warrants a second pair of eyes

Check cache invalidation on detach and the stream synchronization that precedes release of the bound descriptor.

### What should be done in the future

Implement the reduction, pin an approved operation in the registry and compare the edited model against independent zero and restored runs.

### Code review instructions

Begin at `crates/cuda/src/qwen4_runner.rs` and follow the producer and consumer at each site. Inspect `q4_moe_hc_combine_norm` in `crates/cuda/cu/qwen4_hc_ple.cu` before interpreting routed values.

### Technical details

The storage budget follows the three execution phases and five possible sites. Each site can record before and after statistics. A record contains five 64-bit counts and three double precision sums or extrema, for 64 bytes.

## Step 3: Bind activation capabilities to requests and instrument the device

The implementation now accepts one activation descriptor per registry, validates it against the target opened by the runner and publishes summaries through the existing scalar event interpreter. A private operator may attach observations without enabling writes. A local policy explicitly authorizes ablation or one vector and a set of permitted coefficients.

The GPU path instruments prefill, single-row decode and target verification. Each invocation uses the runner stream and fixed storage. A dedicated study compares matched target logits and complete output IDs through revision changes. This entry records the local gates. Hardware measurements require a separate run.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Deliver a live experiment with bounded readout, authorized changes and measurable controls.

**Inferred user intent** — Change a model activation while continuing to use the production generation path and recover the original computation after detach.

**Commit (code)** — Pending the coordinated checkpoint.

### What I did

- Added `crates/inference-programs/src/activation.rs` and the `activation_summary` schema. The handler carries model path, layer and operation. Registry admission resolves a named vector, verifies operator permissions and checks the layer, expert or QSA head. The active model registration is an immutable object tied to the loaded weights. The runner checks object identity when binding a request.
- Added `--activation-policy FILE` beside the private `--program-socket` server option. The policy parser limits its input to the registry's existing artifact budget. A probe descriptor cannot enable a write. A replacement cannot change an older request's attachment.
- Added `crates/cuda/cu/qwen4_activation.cu`, `Q4ActivationArgs` and the runner module `crates/cuda/src/qwen4_runner/activation.rs`. The build script already enumerates CUDA sources and the runtime discovers exported ELF symbols. Neither needs a second registration table.
- Placed calls before the QSA projection, before the attention residual combine, before routed dispatch and after weighted expert projections. The latter separates the shared BF16 output from the routed FP32 partials. Steering applies one fused FP32 multiply-add before BF16 rounding. Zero scale takes no store. Layer ablation removes all three residual contributions while keeping the state updates.
- Added `--study-activations` to `perf_qwen4_cuda`. A disabled arm, a probe, an authorized zero coefficient, unit RMS alternating steering, head/expert/layer ablations and a detached arm share one runner. The panel reverses the nonzero interventions on its second pass. It drains summary records outside the timed generation interval.
- Added a GPU test that checks sentinels around a BF16 slice, a summary collision between two permuted vectors, zero-coefficient identity and the same expert appearing in two different route slots.

### Why

Reusing the existing session, verifier and event drain avoids a second operator protocol. One thread block processes a site in stream order. The reduction order is independent of block scheduling. One thread per channel covers a 128-element QSA head with one pass. Larger vectors are processed in strides. The two stages reuse the same shared scratch.

### What worked

- `cargo test --offline --locked -p inference-programs --lib` passed all four local tests, including the activation admission and pinned-revision cases. The DC-015 module was present for this run.
- `cargo rustc -p cuda --lib --profile check --offline --locked -- --cfg 'feature="cuda"' --extern cudarc=target/debug/deps/libcudarc-8f2111b7ece35e68.rmeta` passed after the constructor fix. The command uses the build script's empty kernel tables, so this checks Rust metadata on the machine without NVCC.
- `cargo rustc -p lunatic-local --no-default-features --bin perf_qwen4_cuda --profile check --offline --locked -- --cfg 'feature="cuda"' --extern cuda=target/debug/deps/libcuda-26260cc0efe206ff.rmeta` type-checked the benchmark.
- A minimal Rust test passed `rustc --edition 2024 --test - --emit=metadata`. The same metadata method type-checked `crates/cuda/tests/qwen4_kernels.rs` with one explicit CUDA library. No GPU assertion was executed locally.

### What didn't work

- The first CUDA Rust metadata command above reported `error[E0451]: fields active, graph_revision, buffers, vector and graph_resets of struct Hooks are private`. Moving the constructor inside the child module fixed the privacy violation.
- `cargo rustc -p cuda --test qwen4_kernels --profile check --offline --locked -- --cfg 'feature="cuda"' --extern cuda=target/debug/deps/libcuda-26260cc0efe206ff.rmeta` reported `error[E0464]: multiple candidates for rmeta dependency cuda found`. Cargo supplied the ordinary crate in addition to the explicitly selected CUDA metadata. A direct metadata invocation with one crate removed that ambiguity.

### What I learned

A probe and an edit use different cache identities. Both change a captured graph's launch arguments. A read-only probe can reuse an existing prompt, in which case the summary has no prefill rows. A write revision must invalidate model state on attach, change and detach.

### What was tricky to build

A graph stores a device address and scalar arguments. The vector and summary allocations therefore live as long as the runner. Changing the revision clears the affected one-row and DFlash graph caches before reuse. The release path synchronizes the owner stream on success or generation error. A failed generation does not publish partial statistics.

### What warrants a second pair of eyes

Check the distinction between a route slot and its expert ID. A layer ablation must clear every routed partial and the shared expert. An expert ablation must clear matching weighted partials only. The raw sum of selected vectors for the all-routes case is eight times the physical row count.

### What should be done in the future

Record actual device fixture results, active versus disabled timing, changed tokens, common-prefix logit deltas and the effects of restoring the unedited model. Device counters are meaningful only when the kernel actually executes.

### Code review instructions

Start with the operator tests in `crates/inference-programs/src/activation.rs`, then inspect the site selection in the runner module. Follow each location into `qwen4_activation.cu`. The direct device test is `LUNATIC_REQUIRE_GPU=1 cargo test --release --locked -p cuda --features cuda --test qwen4_kernels qwen4_activation_summaries_and_selected_writes -- --nocapture`. The benchmark options are `--study-activations --iters 8` with the single-slot Qwen4 target and DFlash2 drafter loaded.

### Technical details

Each request transfers at most `3 phases × 5 sites × 2 stages × 64 bytes = 1920 bytes`. A layer edit can publish at most eighteen records, below the existing 32-record drain page. The counter check requires `finite + nonfinite = selected × width`. The panel uses exact ID and score checks for disabled, read-only, zero and restored paths. Timing measurements require a separate interpretation from correctness.

## Step 4: Exercise the private operator boundary and device fixture

The dedicated socket test now exercises real Unix-domain attach, replace and detach messages against a synthetic target registration. The local startup file is the only source of steering values in the serving process. A Spark run separately verified the real activation kernel on a GPU.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Demonstrate the permission boundary through the real operator API and provide a repeatable experiment for maintainers.

**Inferred user intent** — Make activation observation useful without granting unrestricted model editing.

**Commit (code)** — Pending the coordinated checkpoint.

### What I did

- Added `crates/inference-programs/tests/activation.rs`. The test creates a private directory, opens the real control socket and attaches an observation. It queues a request, attempts a disallowed edit, installs an explicit local policy, replaces the observation with an approved edit and detaches it. Request snapshots retain the correct operation throughout.
- Hardened `activation::install_policy` by opening the file with no final symlink traversal and checking its actual descriptor. It requires a regular file owned by the effective user, without group or other write permission. The parser is limited to the existing 65,536-byte operator artifact budget. The server help lists both flags.
- Added `scripts/02-operator-example.py`. It uses the canonical model directory and the hidden width from the model's `config.json`. It creates a new directory with private access and four files with mode 0600. The policy permits only explicitly named steering on layer zero at the zero and unit coefficients. Ablation remains disabled. The example at the top of the file demonstrates both observation-only and authorized setups.
- Added `scripts/01-compare.py` to count physical rows, verify every present phase and stage, test the zero adjustment and removed contributions and compare matched graph and direct logs. It reports median elapsed time by execution path and prefix state.

### Why

The local file is a separate grant of authority. A socket caller can refer to an approved vector but cannot transmit replacement values or authorize an unapproved scale. The integration test uses a synthetic registration to cover the operator behavior without making permission tests depend on available GPU memory.

### What worked

- An isolated Rust probe using the same libc flags opened a regular file and rejected a symlink with OS error 40. A Python temporary-directory probe verified exclusive file creation and mode 0600 before the example generator used those operations.
- `cargo test --locked --offline -p inference-programs --test activation -- --nocapture` passed outside the restricted socket sandbox. The operator returned revision one for the probe, revision two for the approved replacement and confirmed detach. It rejected an unapproved vector, an unapproved scale, inline vector data and an ablation. Negative file cases included a symlink, directory and group-writable policy.
- `cargo test --locked --offline -p inference-programs --lib` passed all four tests. A synthetic 2,048-wide `config.json` produced a 5,239-byte policy in the temporary example directory. The exact size depends on the length of the model path.
- The coordinating agent reported a real release CUDA test on Spark Sm121a. The `qwen4_activation_summaries_and_selected_writes` fixture completed with one test passed, eighteen filtered out and 0.37 seconds elapsed. This test exercises the device writes and reduction. Full generation remains a separate validation.

### What didn't work

The initial `cargo test --locked --offline -p inference-programs --test activation -- --nocapture` failed with `Error: Operation not permitted (os error 1)` inside the restricted sandbox. The same command passed with permission to bind the integration test's temporary Unix socket. The test retains all assertions.

### What I learned

A tuple of operator credentials and an authorized local policy is still insufficient to change a queued request. The replacement takes effect only on a later snapshot. The test verifies this by entering the old request after the replacement and reading its pinned descriptor.

### What was tricky to build

A path check followed by an independent open would inspect a potentially different object. The startup loader checks the file it actually reads. File permissions are checked independently of the requirement that the socket itself live in a private directory.

### What warrants a second pair of eyes

The policy grants activation edits at one runner. The optional ablation bit authorizes head, expert and layer removals. Operators who need steering alone should leave it false. The runtime does not export raw tensor data.

### What should be done in the future

Run the matched generation panel on Spark and preserve the raw logs before deriving aggregate results.

### Code review instructions

Run the integration test, inspect its rejected artifacts, then follow an accepted descriptor through `Registry::attach` and the captured revision in `Session::activation`. Generate example artifacts with `python3 scripts/02-operator-example.py /absolute/model/path private` from the ticket directory on the serving host.

### Technical details

The summary emits physical fields in the order listed at the top of the operator script. A read-only operation emits only the before stage. An intervention emits before and after records. The expert experiment uses the original expert ID and keeps the other selected outputs unchanged.

## Step 5: Measure the interventions and verify the live operator path

Matched CUDA graphs and direct execution on the Spark and confirmed that both detachment and zero adjustment preserve the original output.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Implement and measure DC-016, preserving enough evidence for independent review.

**Inferred user intent** — Complete the remaining program and research work and keep an auditable record of what was qualified.

**Commit (code)** — 6579cd2

### What I did

Ran `perf_qwen4_cuda --study-activations --iters 8` twice, once with normal graphs and again with `Q4_NO_GRAPH=1`. Captured 16 scoring comparisons and 64 generations in each mode. Generated a private observation and steering policy, and exercised attach, replace, drain and detach on a live single-slot server.

### Why

A kernel fixture cannot establish correct binding, cache ownership, record reduction or detachment. Comparing logits catches an intervention whose effect does not alter the greedy winner. End-to-end timings include the difference in speculative work when output changes.

### What worked

Graph and direct modes produced identical score panels, output IDs, widths and summaries. The observer, zero vector scale and detached controls produced exactly zero logit delta. Nonzero steering, expert and layer intervention each changed eight of eight continuations per mode. The head edit shifted logits by up to 6.049 with unchanged IDs.

### What didn't work

The first HTTP readiness check during the shared server restart returned curl error 7 before model loading completed. Rechecking the model list succeeded. The head edit alone failed to change the continuation, despite the score change. That result is included in the table.

### What I learned

The activation observer kept the full 29-token live cache hit. Revisions 19 and 20 were edits, including the zero-scale control, and both missed. Detach also missed and restored the unedited answer. Revision numbers belong to this server lifetime.

### What was tricky to build

The raw trial checks count verification rows even after a mismatch. A replayed prompt contributes no new prefill rows. The reducer compares before and after separately for each phase. Zeroing one expert must count only rows that selected it.

### What warrants a second pair of eyes

Review that the fixed summary buffer covers all three phases, five sites and two stages, that no nonfinite readings entered the totals, and that both graph and prompt reuse depend on the correct revision. Timing medians here include only two orders.

### What should be done in the future

Use several prompts and a task-specific output metric before considering a behavioral intervention. A change in logits alone provides no evidence of improvement.

### Code review instructions

Run `python3 01-compare.py graph.txt direct.txt | diff -u results.txt -` in scripts. Follow the operator steps in the ticket index and inspect `operator.txt` and `kernel.txt`.

### Technical details

The Q4 target used the existing DFlash2 draft and FP8 KV on GB10. The 65-ID input, alternating vector construction and selected coordinates are explicit in the study. The graph median for a warm DFlash2 generation was 32.968 ms disabled, 32.899 ms observed and 33.061 ms at zero scale. All temporary servers exited. The original service remained running.
