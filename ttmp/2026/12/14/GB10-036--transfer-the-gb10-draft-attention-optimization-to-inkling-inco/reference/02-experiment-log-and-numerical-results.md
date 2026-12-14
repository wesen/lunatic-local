---
Title: Experiment log and numerical results
Ticket: GB10-036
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
LastUpdated: 2026-12-14T11:57:57.631038341-05:00
WhatFor: ""
WhenToUse: ""
---

## A01. Reconstruct attention visibility and the cost ceiling

From the repository root run `python3 "$D/scripts/00-masks.py"`. At 17:00 UTC on 2026-12-14 it read the original 113 graph spans from GB10-007 and reused `02-nodes.py` to charge kernel overlap once. The five serial `q4_df2_attn_ring` invocations per verification round averaged 270.5282832 microseconds in aggregate, median 264.416. Their share of the original **short** graph span was 0.00653527331. Even eliminating that cost entirely would give only 1.00657826× for an unchanged round count and overlap. No result for long context follows from this calculation. See `00-masks.txt`.

The serial reference reads committed keys in \([\max(0,c+t-2047),c)\), followed by proposal rows \([0,t+1)\) for causal Qwen4 or \([0,8)\) for noncausal Inco. Here \(c\) is committed length and \(t\) the query's position in the block. At a full ring, Inco row zero sees 2,055 total keys and row seven sees 2,048. Clamping the sum to 2,048 drops valid context. The independent enumeration compared every address with the 16-way partition for both shapes, all eight positions and 23 lengths. These include the first key, the original microbenchmark sizes, every position within one block of wrap, a repeated wrap and the long GB10-012 length. All 368 rows agreed. All 24 query pairs share a KV head in their respective mapping. Each physical ring through the final supported slot fits signed 32-bit addressing for the specialized shapes.

## A02. Generate independent controls and schedule GPU checks

Commit `cd98d0bd7857264490d690c359b67b59e9317c22` factors the existing Qwen4 reduction into a CUDA template. Its 16:2 causal wrapper preserves the previous symbol. Its 32:8 noncausal wrapper has the same 256-thread geometry. Both assume head width 128 and window 2,048 on SM 12.1a. The generic route is unchanged. The integration test covers an empty and full ring with reversed physical slots. It makes the oldest visible keys much heavier than other ring positions. One BF16 unit on this positive-valued fixture allows final rounding of nearby FP32 reductions. `rustfmt +1.90.0 --edition 2021 --emit stdout` parsed both changed Rust files. The CUDA template follows the existing `LF_DEV` and `LF_KERNEL` pattern from `qwen4_ops.cu`.

`python3 "$D/scripts/01-generate.py"` reads the two pinned GB10-029 CUDA probes and extracts the original Qwen4 body from `git show f93ca08:crates/cuda/cu/qwen4_dflash2.cu`. Its generated `.generated/01-bench.cu` has SHA-256 `7a8a8e9a2e8d75cec041b27dd07b7d4eb03f853961142b588dd8bbdbb087a778`. See `01-generate.txt`. The prior benchmark protocol uses seed 20260811, nine measurements of 32 launches for each shape and position, and host FP64 comparison for all elements. The Qwen4 wrapper must also agree with the original paired kernel exactly. Inco alternatives cover one, two and four heads per block. Four is the largest same-KV group. Use the GB10-029 range of reduction widths, excluding shapes exceeding the original shared-memory limit.

Set up the isolated GB10-002 tree `inco36` at `cd98d0b`. Include these scripts, the generated probe, GB10-029 `04-test.sh` and GB10-012 `00-record.py`. From the parent run `bash inco36/$D/scripts/01-hardware.sh inco36 >gb36-hardware.log 2>&1` and save its exit code in `gb36-hardware.rc`. The job was queued as `gb36-hardware`. The Rust test harness runs the full Qwen4 integration binary, then memcheck, racecheck and synccheck on the two ring cases.

## A03. Register the whole-request experiment

After the hardware checks, run `bash inco36/$D/scripts/02-pipeline.sh inco36` from the same parent. This was queued as `gb36-paired` at 17:04 UTC. Verify six exact Qwen4 comparisons before the two release builds. The initial build deletes only the new dispatch arm. The second restores it. GB10-012 instrumentation saves answer and follow-up IDs after the timed section. Temporary changes to both files are restored. The production app does not use the instrumentation.

Each version first runs the existing five-case parity harness. The ordinary controls use 8,192 and 31,744 input tokens, exactly GB10-012's sizes. Four independent launches in serial, pair, pair, serial order repeat tg128, both long-context follow-ups, GB10-004's three short HTTP prompts and GB10-006's 40 requests. Reverse order balances linear clock drift. The already provisioned Spark inputs matched hashes `47a1ada8082a615aa24a4f05323378e51595da09270d18635595994c1073e7aa` and `28d851adc27b96b20fccb2d8b94cd7fde7a2852ef9aab10483509cbd0c64c8b9` respectively. The draft configuration SHA was `d094e435eb939e01fca6297f637c5af35e3da4b552f8e1ab0a181cd278a1cefa`. The hardware and release results are pending at registration.

## A04 · 2026-12-14 17:22–17:24 UTC · Validate joint direct and HTTP analysis

From the repository root run `python3 ttmp/2026/12/14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/scripts/04-probe.py`. This [synthetic control](../scripts/04-probe.py) reuses actual raw rows from GB10-008 and GB10-012 for all four trial slots. The first parser expected an extra newline after ENDHTTP when the next block immediately began. The split had consumed that newline. Supplying the section terminator explicitly fixed the check. The [probe output](../scripts/04-probe.txt) then reported 0% change on seven measures, including 108.6 for the 40-request category statistic. A corrupted final follow-up position was rejected.

For the real trace, use [04-reduce.py](../scripts/04-reduce.py) from the repository root with the filename of the paired log, optionally gzip compressed. It reuses GB10-004 `21-verify.py` for the three short prompts and GB10-006 `03-summary.py` for 40 categorized requests. Temporary split logs stay in this ticket. Short HTTP reports the within-run median of first-to-last SSE content rate across nine rows. The type statistic is the mean of eight medians, each formed from five one-decimal per-request rates. Also report pooled decode intervals over pooled post-first-token wall time and pooled completion tokens over pooled whole-request time. For each statistic, compare the mean of the two trial values per arm and show both individual ratios. For long retrieval require the same stop-inclusive answer, all 128 continuation IDs and final live position against ordinary decode. The intermediate answer position can be ahead because Inkling rolls back the unused part of a speculative round before the next user turn.
