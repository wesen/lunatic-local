---
Title: Experiment log and numerical results
Ticket: GB10-021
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
LastUpdated: 2026-12-13T22:49:15.505844861-05:00
WhatFor: ""
WhenToUse: ""
---

# Reusing the stable input to Qwen3.5 and Qwen3.6

All times are UTC 2026-12-14. Use one GPU and the GB10-016 dev tree `moe`. Source control before this ticket is `7774301`. The tree also contains the Qwen4 HC patch which this binary does not execute. GB10-011 `07-stream.py` supplies the public background. Its 16,820-character text SHA-256 is `35e921bfe8cc05985eb39de0ceb6f86c66869f4873a4d3b133ab259683c7fb81`.

## P01 · 04:15:57–04:16:36 · Render and split without cache

Run [00-build.sh](../scripts/00-build.sh) with `moe before` and [01-probe.sh](../scripts/01-probe.sh) with `before`. The [build](../scripts/00-build.txt) temporarily inserts [00-history.rs](../scripts/00-history.rs) and [00-split.rs](../scripts/00-split.rs) in the existing CLI probe, preserving tokenizer, engine and template. Both chat prompts have lengths 6,805 and 6,833 with a common prefix of 6,801. The four remaining IDs on the first turn are 248068, 198, 248069 and 271. They are absent before the six digits on turn two. [Original transcript](../scripts/01-before.txt) shows a real zero hit on both models. The second prefills took 1.505745462 and 1.876043696 s.

A separate 1,063-token test contains the first 1,043 IDs verbatim. For dense the full hit, fresh split at 1,043 and fresh split at 1,024 all produced the same 16 IDs. Routed generation matched 10/16 on the hit. Splitting fresh at 1,043 reproduced the hit exactly, while splitting at 1,024 reproduced cold exactly. This localizes the difference to the partition used for prefill. The differing predictions occur after an end token in this fixed-count probe. It is a numerical regression and does not by itself establish a different visible reply.

## P02 · 04:23–04:24:14 · Store the last complete chunk before the tail

Apply [02-policy.diff.gz](../scripts/02-policy.diff.gz) to `7774301` in a clean tree with the tracked Qwen35 test from this ticket. Run [02-check.sh](../scripts/02-check.sh) with `moe after`, which uses the scripts in GB10-016. The [test and probe record](../scripts/02-after.txt) includes all source and binary hashes. The four CUDA integration tests passed. The test uses two full 32-token chunks from the existing fixture plus three tail tokens, changes the tail and appends a turn, compares ordinary and sampled generation with a reset, then forces a miss by editing before the boundary. It checks explicit priming separately.

| Check | Dense | Routed |
|---|---:|---:|
| 6,833-token history, restored IDs | 6,144 | 6,144 |
| Restored prefill seconds | 0.185990562 | 0.250967529 |
| Fresh prefill seconds | 1.493081920 | 1.910000636 |
| Edited hit | 0 | 0 |
| 1,063-token probe restored IDs | 1,043 | 1,024 |
| Equal generated IDs in probe | 16/16 | 16/16 |

## P03 · 04:24:14–04:24:42 · HTTP reuse

GB10-011 `08-serve.sh moe/target/debug FAMILY plain 8192 1 long`, replacing FAMILY with [dense](../scripts/03-dense.txt) and [moe](../scripts/03-moe.txt). Run GB10-011 `09-reduce.py 03-dense.txt 03-moe.txt` for [the paired result](../scripts/03-summary.txt). Both follow-ups report 6,144 cached tokens and exactly 712584. Complete response times were 491.404 and 361.372 ms respectively. The long first request of 4,545.402 ms on routed is atypical. A release build was active concurrently on the CPU. Use the timing here for diagnosis. The short routed arithmetic control still included a stray reasoning tag.

## P04 · 04:34:24–04:35:19 · Preserve explicit checkpoints and test seeded continuations

[04-check.sh](../scripts/04-check.sh) with `moe verify` selects [04-build.sh](../scripts/04-build.sh) and [04-history.rs](../scripts/04-history.rs). A generation-specific helper now chooses when to save the two end states. Explicit `save_prefix_ckpt` and `prime_prefix` retain their contract. TP2 sampled generation uses the same policy on both ranks. The [final run](../scripts/04-results.txt) passed all four tests, repeated both 16/16 greedy checks, and produced the following paired times for a new 6,828-token prompt sampled at temperature 0.7, top-k 20, top-p 0.95 and seed 37.

| Model | Matched sample IDs | Reused | Hit seconds | Reset seconds |
|---|---:|---:|---:|---:|
| Dense | 16/16 | 6,144 | 0.196163454 | 1.509507460 |
| Routed | 16/16 | 6,144 | 0.265223099 | 2.053127032 |

The token cap follows the original prefix probe. These are individual comparisons. Use a balanced run for final service latency.

## P05 · 05:32:57–05:34:46 UTC · Paired release service measurements

From the parent of the Spark trees, run `bash repo/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/05-abba.sh` and save stdout and stderr together. The two binaries are [routed](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/10-release.txt) (SHA-256 `fc30cf2dd90cc198d95069a0f867c8d2596d47f5366567c57ffc164327efc613`) and [sampled](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/04-release.txt) (`e29e9984c77533e2f5868d7a6780a8af76a47e6b4af1235b90c022a959d57a1f`). The latter incorporates `b44b49f` and changes to other models. `git log 7774301..d439739 -- crates/cuda/src/qwen35.rs crates/cuda/src/engine.rs` lists only `b44b49f`. Both use a plain GGUF server, 8,192 context positions and one slot. The [driver](../scripts/05-abba.sh) calls the shared GB10-011 service wrapper. Every arm starts a fresh server for the initial history and the associated follow-up. The order within each model is original, revised, revised, original. The server runs the shared client controls first.

Save [05-abba.txt](../scripts/05-abba.txt) and run `python3 05-reduce.py 05-abba.txt >05-summary.txt`. The [reducer](../scripts/05-reduce.py) checks equal input histories across arms, prompt lengths, exact answers and stops, answer digests and reported cache hits. The [summary](../scripts/05-summary.txt) retains four individual times and the median of each pair per case. Each first request completed with `485217` and each follow-up with `712584`, six output tokens each. Every first request reported zero reuse. Follow-ups had hits of [0, 6144, 6144, 0]. These are observed pairs and support no population confidence interval.

| Model and turn | Original first event ms | Revised first event ms | Original complete ms | Revised complete ms | Complete ratio |
|---|---:|---:|---:|---:|---:|
| Dense first | 1507.353 | 1503.642 | 1599.252 | 1596.273 | 1.002× |
| Dense follow-up | 1510.984 | 202.214 | 1603.190 | 295.138 | 5.432× |
| Routed first | 2075.321 | 1910.380 | 2165.473 | 1998.985 | 1.083× |
| Routed follow-up | 1890.104 | 264.662 | 1979.590 | 353.675 | 5.597× |

The timer begins before the HTTP request and observes the first nonempty content or reasoning SSE delta. The full endpoint is the end of the stream. The largest first-turn variation is original routed, 2345.017 and 1985.929 ms, with zero reused tokens in both arms. The shorter follow-up is the claimed effect.

## P06 · 16:16–16:17 UTC · Revalidate the evidence and draw the chart

Requiring all exact response digests and both vectors of cached-token counts left [the prior reduction](../scripts/05-summary.txt) unchanged. `python3 05-reduce.py 05-abba.txt | diff -u 05-summary.txt -` printed no diff. `MPLCONFIGDIR=/tmp/gb10-mpl python3 06-plot.py` uses the saved observations. I inspected [the result](../scripts/gb10-021-conversation.png) for labels, units, order and first-event and complete medians. The warm-up and control requests do not appear in this chart.
