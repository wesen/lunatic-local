---
Title: Diary
Ticket: DC-001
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
LastUpdated: 2026-12-19T19:57:40.993697365-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## 2026-12-19 — Initial evidence

The two historical reducers matched the saved output byte for byte. In crates/cuda/src/qwen4_runner.rs the device commit precedes the sink loop. Inspect actual reuse before inferring a stale-state bug. Start with a forced stop after the first match.

## Step 1: Isolate the Spark baseline

I checked the machine and the prior experiments before changing the runner. The Spark has the checkpoints and toolchain needed to run this study. Other inference processes are resident, so timing results need an explicit account of contention.

### Prompt Context

**User prompt (verbatim):** "Ok, implement them, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

After each ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
 Commit and push the bsidian vault when done (go-go-parc vault)."

**Assistant interpretation:** Implement the three research tickets, preserving evidence and publishing a report per ticket.

**Inferred user intent:** Test the compiler against actual GPU execution while keeping the sampler PR independent.

**Commit (code):** Baseline cb8c05d on research/decoding-compiler.

### What I did

- Checked the GB10-028 and GB10-041 reducers, pinned tools/compiler-toolkit at 77ed3c7d and copied the workspace manifests and crates to bling in data/lunatic-spark/dc-20261219.

### Why

- Building in a fresh directory avoids changing the installed 0.4.8 service.

### What worked

- SSH, tmux 3.4, CUDA 13.0, Cargo 1.100.0 and the existing q4 and draft directories were accessible. The earlier reducers matched their recorded output.

### What didn't work

- `ssh -o BatchMode=yes -o ConnectTimeout=6 bling 'hostname; pwd; uname -m; nvidia-smi --query-gpu=name,memory.used,utilization.gpu --format=csv'` reported `Could not resolve hostname bling: Name or service not known` in the sandbox. Approved SSH worked. `./lunatic-local info q4 --ctx 4096 --slots 1` on 0.4.8 reported `Error: No such device (os error 19)` for the HF directory.

### What I learned

- The deployed executable predates probe. Build this checkout and use the native HF harness for model loading.

### What was tricky to build

- Host directory q4 includes disk-backed weights. Device memory is shared. Keep existing services running and check actual working set.

### What warrants a second pair of eyes

- Confirm no service changes and compare driver load before interpreting elapsed time.

### What should be done in the future

- Add observability at the existing stream synchronization and force termination within a round.

### Code review instructions

- Read Qwen4Cuda::generate_inner and q4_df2_accept_advance together. Rebuild with the command below.

### Technical details

- `cargo build --locked --release --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda --bin lunatic-local` in tmux dc-bootstrap.

## Step 2: Distinguish device progress from terminal delivery

I added an opt-in study entry to the HF runner and a matrix in perf_qwen4_cuda. The original CUDA graphs still execute every forced block. A complete prompt checkpoint is the reusable object tested after each stop.

### Prompt Context

**User prompt (verbatim):** See DC-001, reference/01-diary.md, Step 1.

**Assistant interpretation:** Qualify the actual exits a compiled controller would use.

**Inferred user intent:** Identify a safe substitution point for a checked width decision.

**Commit (code):** 39a94e6 — DC-001 Trace Qwen4 verification and qualify forced stops against prompt replay. Research setup 7fccebd.

### What I did

- Ran `target/release/perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --verify-sampled` on the clean baseline. Then compiled the harness and ran the same model with `--qualify-rounds`. The initial synthetic prompt has 38 tokens. Cycling its IDs to 2,045 moves the first verify three rows before the indexer transition.

### Why

- An unforced smoke test rarely covers a match at every position. Supply an ordinary continuation as the first draft block and change exactly one ID to force a mismatch. A second device round checks that the correction became the next anchor.

### What worked

- Original sampled parity 3/3. `python3 scripts/01-check.py scripts/dc1-qual.log` from this ticket verified 192 forced cases, 88 partial deliveries and a maximum gap of 15. Four append checks matched after reset, with 0 and 1,536 cached rows. Benchmark logs exclude compiler warnings.

### What didn't work

- The new `target/release/lunatic-local info ../q4 --ctx 4096 --slots 1` still returned `Error: No such device (os error 19)`. `probe --json` detected SM 121 with 52.6 GiB free. Native HF loading and both runs succeeded. `sha256sum ../draft/model*.index.json` reported `No such file or directory` for the unsharded draft. Recorded config identities below.

### What I learned

- A 16-row verify at position 38 can advance to 54 after delivering one token. The prompt checkpoint is independent of this temporary tail.

### What was tricky to build

- The device overwrites the proposal buffer when drafting the next block. Preserve the input block on the host and compare its prefix against the output after synchronization. Record before exiting the sink loop.

### What warrants a second pair of eyes

- Verify that retained_inputs labels the physical delta. No assertion treats the unconsumed device tail as the next request history.

### What should be done in the future

- Retain the forced first block as a test input while comparing generated and native choices on all unforced blocks.

### Code review instructions

- Run `bash scripts/00-run.sh ../q4 ../draft` using the ticket-relative script from the workspace root. Inspect the forced block, verify_span and cached_tokens checks.

### Technical details

- Driver 580.178.04, CUDA 13.0, GB10. SHA256 Qwen config a8ef46632c62dbc4a69372d806da844df0a7add1da899a8c9d4b973666f684e7, weights index d9a3a102b669ec1be69fb9fd532e4f8dab63a6505240c677ae3a276ab215294c, draft config 62812584d0cb5a1824a8141d7996cd546a97df952fe785a8e6e0c07e96a0801f. Token comparisons cover the model stream, including terminal callbacks. No server changes.
