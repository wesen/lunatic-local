---
Title: Experiment log and numerical results
Ticket: GB10-024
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
LastUpdated: 2026-12-13T23:35:47.598798287-05:00
WhatFor: ""
WhenToUse: ""
---

# Seeded single-slot target verification

Dates below are 2026-12-14 UTC. All experiments use the native RadixArk Qwen4 pair and a single GB10. Prepare a private tree named `budget` as in GB10-023, preserving the `.probe-root` sentinel, and run from its parent. Put the [generated public workload](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/01-inputs.py) at GB10-022/scripts/inputs.json in the tree. Set `d` to this ticket's scripts directory there. Use a separate tmux session for each operation and avoid overlapping GPU consumers. The CLI additions in [00-probe.rs](../scripts/00-probe.rs) replace the parity section only while compiling. [00-build.sh](../scripts/00-build.sh) saves each binary independently and restores the CLI source. The Rust release optimization profile differs from the development build used here (`opt-level=1`, no debug info). All reported harness rates count output intervals, `(length − 1) / verify_secs`. Generation timing omits prefill and the initial proposal. Every comparison saves complete input and output ID vectors.

## S01 · 04:38:29–04:42:03 · Positive-temperature baseline

Use `db466315`. Run `bash "$d/00-build.sh" budget before` and `bash "$d/01-compare.sh" before --iters 512`. See [build](../scripts/00-build.txt), [launch](../scripts/01-compare.sh) and [rows](../scripts/01-before.txt). With the draft attached the structured case runs zero speculative rounds at 52.504606 tokens/s. Ordinary rate 56.411. Only the greedy code control runs any rounds, 34. This isolates the dispatch restriction before adding sampling.

## S02 · 04:44:03–04:46:58 · Reuse the ordinary GPU sampler

Use `e2c5832` and substitute `first` for `before` in S01. [Build](../scripts/02-build.txt) succeeded in 8.66 s. The graph cache now distinguishes sampling and greedy choice. Each speculative row gets `seed + (emitted + row) × 0x9E3779B97F4A7C15` modulo 2⁶⁴. Rejected guesses consume no future draws. [02-first](../scripts/02-first.txt) passes three additional comparisons for truncation, repetition and prefix consistency. From the evidence directory use [the shared reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/03-analysis.py) with `01-before.txt 02-first.txt`. [02-summary](../scripts/02-summary.txt) lists 8/8 paired matches and all original ordinary answers preserved.

| Case | IDs | Rounds | Accepted / proposed | Draft tokens/s | Ordinary tokens/s |
|---|---:|---:|---:|---:|---:|
| Warm-up | 32 | 16 | 15 / 56 | 38.126 | 55.806 |
| JSONL | 512 | 68 | 443 / 852 | 142.139 | 57.066 |
| Greedy code | 128 | 34 | 100 / 210 | 61.547 | 58.867 |
| Prose | 128 | 72 | 55 / 224 | 43.668 | 57.207 |
| Callback stop | 5 | 3 | 2 / 17 | 47.575 | 57.317 |
| Sampled code | 128 | 37 | 95 / 203 | 103.517 | 57.749 |
| Wrapping seed | 128 | 70 | 59 / 218 | 45.749 | 56.368 |
| Repeated prose | 128 | 72 | 55 / 224 | 71.868 | 57.228 |

The first JSONL request uses temperature 0.6, top-k 20, top-p 0.95 and the first published saturation seed without a presence penalty. The control uses 0.7, 8, 0.9 and min-p 0.05. Results include fresh capture for previously unused graph variants. The cold and repeated prose cases use identical IDs and work counts. This is a functional probe with timings.

## S03 · 04:57:23–05:00:55 · Long failure

Run `bash "$d/01-compare.sh" first --iters 8192 --solo`. [03-long](../scripts/03-long.txt) ends with the expected assertion failure. [03-summary](../scripts/03-summary.txt) uses the reducer with this one path. The first 5,683 output IDs match. Draft time 40.835883973 s, rate 200.583389 tokens/s versus 55.765080 ordinary. Exclude from verified speedups. Run `python3 06-prefix.py 03-long.txt` with the sibling greedy results present. [06-prefix](../scripts/06-prefix.txt) shows 72 differing positions. The speculative answer is identical to all 8,192 greedy IDs. At offset 5,683 the speculative answer chooses 15, plain 24. The expected sampler seed is 12929778519495673272 and SplitMix uniform variate 0.7772482633590698. GB10-026 investigates.

## S04 · 04:52:54 build, 05:00:55–05:02:10 tests · Context reserve

At `71ef538` run `bash "$d/00-build.sh" budget tail`. [Build](../scripts/04-build.txt) succeeded. Execute [04-edge.sh](../scripts/04-edge.sh) first with `first --solo`, then with `tail`. The 512-token slot forces the last output into the verifier's reservation after the 150-token prompt. The [initial attempt](../scripts/04-short.txt) matches 329 IDs then stops, 32 short of ordinary. The [corrected attempt](../scripts/04-tail.txt) matches 361/361 using the ordinary loop for the final 32 outputs. Both perform 45 rounds with 283 accepted of 539 offered. The [reduction](../scripts/04-summary.txt) uses `04-short.txt 04-tail.txt`. The initial two-prompt control has no reference for the additional six cases. Inspect the prefix column and own-pair equality in those rows.

## S05 · 05:02:11–05:02:55 · Permanent regression

Run [05-check.sh](../scripts/05-check.sh) with `budget` at `71ef538`. The unmodified CLI subcommands `--verify-sampled` and `--verify-parity` [both returned 3/3 exact](../scripts/05-check.txt). This mode requires at least one draft round so a silent fallback cannot validate itself. The long case S03 remains a required separate gate.

## S06 · 05:14–05:31 UTC, reconciled at 16:10 UTC · Restore all 8,192 choices

Run the control procedure in [GB10-027 QSA04](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/reference/02-experiment-log-and-numerical-results.md). It uses this ticket's generated CLI combined with the presence configuration, exact candidate selection and `verify_span`. [R01](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/00-compare.txt) showed earlier that S03's first disagreement came from different logits with the same row seed. The crossing from full attention to indexed attention at 2,048 changed values stored for subsequent rows. At position 2,035 the corrected worker verifies 13 inputs, then switches attention mode. The first 5,683 equal IDs concealed state drift until that later sample.

| Run | Exact sequences | Structured IDs | Rounds | Accepted / proposed | Direct DF2 / ordinary tokens per second |
|---|---:|---:|---:|---:|---:|
| [512 and controls](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-mixed.txt) | 8/8 | 512 | 67 | 444 / 837 | 179.169 / 56.677 |
| [Long with no penalty](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-long.txt) | 2/2 | 8192 | 905 | 7293 / 12668 | 187.590727 / 54.972833 |
| [Long with unit penalty](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-public.txt) | 2/2 | 8192 | 940 | 7258 / 12928 | 180.307802 / 54.935702 |

[Reproduction summary](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-summary.txt). The output budget is applied by the stream sink, which can stop within the final set of verified positions. Acceptance counts include verification of that full final set. The recorded performance is descriptive. Host compilation overlapped the direct runs. The independent [release server measurement](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/08-summary.txt) and [subsequent interleaved service trials](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/06-summary.txt) provide a more appropriate measure of a complete request. They also incorporate other optimizations. No part of the gain from GB10-029 or GB10-030 is attributed to the sampling work here.
