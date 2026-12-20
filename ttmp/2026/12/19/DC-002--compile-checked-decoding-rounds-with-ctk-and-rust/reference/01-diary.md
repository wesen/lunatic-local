---
Title: Diary
Ticket: DC-002
Status: active
Topics:
    - inference
    - compilers
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-19T19:57:46.879058675-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## 2026-12-19 — Initial evidence

The archived Rust policy passed all 264 vectors and 8,976 boundary checks using the current runner expression and real host helper. This checks translation on the grid only. Begin with the policy and calculus in ~/Downloads/Compiling-the-Decoding-Round.zip.

## Step 1: Check the fixed-candidate lowering and generate a Rust plan

I ported the finite calculus and the policy experiment from the user-provided archive. The compiler now checks the finite interpretation of the fixed-candidate verifier and emits a typed width plan. It relies on the backend for the actual target evaluation and state updates.

### Prompt Context

**User prompt (verbatim):** See DC-001, reference/01-diary.md, Step 1.

**Assistant interpretation:** Compile the Qwen4 decision and check the fixed proposal transformation.

**Inferred user intent:** Make the runtime decision replaceable without adding an interpreter to the decode loop.

**Commit (code):** 76edc00 — DC-002 Check fixed-draft rounds in CTK and lower width decisions to fused CUDA execution.

### What I did

- Imported CTK through the submodule source entry. The probe `node --input-type=module -e "import {tk} from './tools/compiler-toolkit/packages/toolkit/src/index.ts'; console.log(typeof tk.ir)"` printed function. Added fixedDraw lowering and finite prefix enumeration. Moved the original branch into DflashRound::choose, retained verify_span and passed a plan to run_df2_round.

### Why

- The ordinary draw tags each binary outcome with its equality flag. A random proposal still needs the full residual. Both semantics must include the next continuation, since dropping the tag can change which position is evaluated.

### What worked

- Node 24.18.0 ran 15 tests with checks off and on. Strict TypeScript 7.0.2 checking passed. `cargo test --offline --locked -p cuda --lib round_tests` passed. The compiler rejected an unready 16-row leaf and matched 111 unforced recorded decisions.

### What didn't work

- `node tools/decoding-compiler/compile.mjs` first emitted `MODULE_TYPELESS_PACKAGE_JSON`. Added a local private module declaration. `which tsc` returned `tsc not found`. Used the existing toolkit checkout’s tsc and @types/node to check the pinned sources.

### What I learned

- A four-token observer sees at most four draft bits, so the qualification pass checks 1+2+4+8+16 distinct prefixes. It cannot prove equality of real GPU logits.

### What was tricky to build

- An injected first block exercises the fused operator but cannot count as a controller decision. The replay distinguishes injected inputs from natural follow-up rounds.

### What warrants a second pair of eyes

- Review the source-to-matrix comparison before trusting the fixedDraw operation. Read the generated plan and shape guard independently of semantic examples.

### What should be done in the future

- Compare the recorded observations against instrumented runs on bling.

### Code review instructions

- See tools/decoding-compiler/README.md, calculus/ir.ts, compile.mjs and crates/cuda/src/host.rs. Regenerate in check mode and run the unit test.

### Technical details

- The loader uses relative imports from tools/compiler-toolkit/packages/toolkit/src/index.ts at tag v0.2.0. No npm toolkit installation is required. Generated vectors preserve comparison inputs as FP32 bits.

## Step 2: Run both modes on the GPU

I tested direct substitution after the observation pass and compared structured traces with the DC-001 recording. The records contain the first-round overrides as well as natural decisions.

### Prompt Context

**User prompt (verbatim):** See DC-001, reference/01-diary.md, Step 1.

**Assistant interpretation:** Run the existing state qualification with the candidate compiler.

**Inferred user intent:** Establish that compiled dispatch preserves the tested runtime observations.

**Commit (code):** 76edc00 — DC-002 Check fixed-draft rounds in CTK and lower width decisions to fused CUDA execution.

### What I did

- Built the same CLI on bling. In tmux dc2-qual, ran `target/release/perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --qualify-rounds --round-policy observe` then repeated with compiled. Split the log at POLICY and QUALIFIED, retaining the load summaries separately.

### Why

- Observation compares the native and generated plans in situ. The second run actually selects the generated branch, testing that the runner consumes the plan.

### What worked

- Both passed 192 forced cases and four append checks. Each log matched all 303 recorded rounds over 196 cases, including eight long-context graph rows. The original accounting checker gave 88 partial deliveries per mode.

### What didn't work

- No divergence observed. Renderer and Inkling had been stopped since DC-001, so elapsed time was excluded from this comparison.

### What I learned

- Changing the controller can be isolated from verification. Hand-fed first blocks test unknown outcomes but cannot establish which action the controller would have taken.

### What was tricky to build

- The native log predates the forced marker. The reducer excludes this new field and the elapsed and control clocks, keeping all common execution fields.

### What warrants a second pair of eyes

- The runner checks complete token arrays. Log equality adds anchors, widths and positions. It cannot compare every device tensor.

### What should be done in the future

- Compare live costs with all policies in the same process in DC-003.

### Code review instructions

- From repo root run `python3 ttmp/2026/12/19/DC-002*/scripts/01-compare.py ttmp/2026/12/19/DC-001*/scripts/dc1-qual.log ttmp/2026/12/19/DC-002*/scripts/{observe,compiled}.log`.

### Technical details

- VerifyHead and graph cache remain native. The production path selects Native. Only the benchmark requests generated decisions.
