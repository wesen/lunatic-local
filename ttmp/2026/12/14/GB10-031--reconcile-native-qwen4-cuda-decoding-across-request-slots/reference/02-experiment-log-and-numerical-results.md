---
Title: Experiment log and numerical results
Ticket: GB10-031
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Chronological test inputs, raw artifacts, controls, numerical results and limits."
LastUpdated: 2026-12-14T10:47:20.076220551-05:00
WhatFor: ""
WhenToUse: ""
---

# Native Qwen4 slot comparisons

## M01 · 2026-12-14 15:49 UTC · Confirm the earlier discrepancy

The [GB10-020 trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/05-parallel.txt) covers two 128-token greedy requests with two active slots and DFlash2. The [GB10-023 trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/08-inkplain.txt) uses the same prompts on Inkling with speculation disabled. Run `python3 00-revisit.py` in this ticket's scripts directory. [Source](../scripts/00-revisit.py), [reduction](../scripts/00-summary.txt). Within each pair the complete request SHA-256, history SHA-256, prompt length, generation cap and delivered length agree. The model, request order and scheduling path are independent axes. A fixed request produced different text on overlap.

| Engine | Prompt | Equal leading characters | Serial / simultaneous total characters |
|---|---|---:|---:|
| Qwen4 | Python LRU | 57 | 490 / 551 |
| Qwen4 | Customer records | 137 | 295 / 295 |
| Inkling | Python LRU | 48 | 436 / 435 |
| Inkling | Customer records | 24 | 258 / 261 |

These are Unicode character positions, not token indices. The Qwen4 completions first disagree at an import and within the numeric fields respectively. They are sufficient to reproduce the user-visible observation. They cannot distinguish different target arithmetic from erroneous memory references. The Inkling comparison requires separate controls because the two implementations do not use the same batching code.

## M02 · 15:55–15:57 UTC · Freeze a deterministic experiment

At `d57cf0b` the native `Qwen4Cuda` stores recurrent state in BF16 when multiple slots are allocated, even with only one request active. The hyper-connection projection uses the two-way reduction on one row and on single-request speculative blocks, but a different reduction on batches. In `step_batched_slots` a short-context bucket chooses the graph branch even if graph capture is disabled, leaving no launch in the empty graph case. The indexer's ring capacity differs at multi-slot prefill and at single-slot prefill. Those observations give separate candidate explanations. This stage does not attribute any result to them.

The existing GB10-024 build script accepts a replacement `00-probe.rs` fragment at the parity branch. The minimal host probe `printf 'fn main() {println!("ok");}\n' | rustfmt +1.90.0 --edition 2021 --emit stdout` produced a formatted function with rustfmt 1.8.0. The combined Rust source parsed successfully. An [archived syntax-check source](../scripts/00-joined.rs.gz) has uncompressed SHA-256 `33814037baa02d8570fea7fe864dae727aab208c9687023a1085a68fcd2de08f`. The injector adds a separating newline. Use its recorded hash for the actual build. `bash -n` accepted all three shell scripts and Python compiled the reducer. This establishes syntax only.

[00-probe.rs](../scripts/00-probe.rs) uses the native tokenizer, chat renderer and worker APIs. It sets the slot count separately for each test process. The serial reference is `generate_stream` with no draft. The scheduled calls use `reset_seq_slot`, `prefill_ragged_slots`, `step_batched_slots` and `step_batched_spec_slots`. Distinct runs place the same request in slot zero and one, swap physical slots while retaining active order, swap order while retaining slots, and duplicate the input to test prefix cloning. Each returns raw ID lists without stopping on text. The case limits reproduce the archived requests or use shorter diagnostics for dispatch and long contexts. Group sizes test two and three, graph buckets 4 and 8, then optionally the sixteen-row arithmetic switch and maximum capacity.

[01-build.sh](../scripts/01-build.sh) preserves the original server source and restores it on exit. The four variants change neither the CUDA kernels nor the checkpoint. They test the original, the two-way row reduction for up to sixteen batched rows, FP32 recurrent storage, and their combination. [01-run.sh](../scripts/01-run.sh) adds controls for explicit eager execution, a batch spanning the 2,048 attention boundary and positive-temperature selection with a presence penalty. The per-position sample step is the production increment with wrapping addition. [01-matrix.sh](../scripts/01-matrix.sh) orders these calls. Run `bash <ticket>/scripts/01-matrix.sh penalty` from the experiment parent with the GB10-024 injection harness and GB10-022 input bundle available. The Spark tmux session `gb31-matrix` waits for `gb22-corpus` to end before beginning even the first build. No timing samples from the two tickets should overlap. The complete ID list and timing are compared by [01-analyze.py](../scripts/01-analyze.py). Include the original references first.

## M03. Move the graph-mode test to the branch that selects execution

At `6e08dfd1d002c51bb56f61b1523aa21d56a101f5` the short batch bucket is selected only when the request has short context and graphs are enabled. Before the change, a recognized bucket followed the graph branch even when `ensure_graph_batch_short` returned successfully without capturing. The optional graph was then absent. Only the other branch executed the eager forward. `sample_logits_gpu` could read stale scratch. A batch size of one does not exercise this path because the smallest captured bucket is two.

The final patch removes the redundant inner flag test and uses the same branch decision as the other batch paths. The Rust file parsed under rustfmt 1.90 and `git diff --check` passed. Hardware comparison queued at 17:08 UTC on the `slots37` Spark tree. From the parent use `bash slots37/$D/scripts/02-graph.sh slots37` with the original matrix inputs. It runs the same 16-step direct client four times across graph and eager with greedy and seeded sampling. The two single-slot replays, two ordinary reference streams and one two-row call produce six streams per setting. `python3 02-graph.py 02-graph.txt` compares the two executions for all 12 combinations. A passing result here would not establish numerical agreement between different batch shapes.

## M04 · 2026-12-14 17:38–17:39 UTC · Separate equal inputs and equal physical shapes

Run `python3 03-probe.py` in the scripts directory. A [stand-in matrix](../scripts/03-probe.py) with swapped rows and exact duplicate IDs [produced](../scripts/03-probe.txt) one interval/s from two one-interval completions sharing the same two-second timer. The swapped pair was equal and the duplicate check found one distinct row. `python3 03-reduce.py 01-matrix.txt` checks all ten sections before invoking the original `01-analyze.py` once in acquisition order. Temporary split files stay inside this ticket. That keeps the same reference map across variant builds and uses the prompt token sequence and sampling regime as the key. [03-reduce.py](../scripts/03-reduce.py) reports permutations and duplicates separately from matches to the isolated single-sequence reference. The empirical intervals/s include paired step overhead and CUDA graph setup. They exclude prefill and have a different time boundary than client rates.
