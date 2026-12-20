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
