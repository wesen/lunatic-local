---
Title: Experiment log and numerical results
Ticket: GB10-006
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
LastUpdated: 2026-12-13T20:19:12.76665162-05:00
WhatFor: ""
WhenToUse: ""
---

# Public one-stream comparisons

## C01 · 2026-12-14 01:21:49 UTC · Recover the experiment definitions

The [sxuff client](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py) uses three prompts and three repetitions. GB10-004 scripts/14-http.py checks its SHA-256 and uses the literal prompt list. Published [numbers](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2), README blob e48c2a38c246c16f93daf11eeb17c8813bc12b9b, give 66.69 and 83.34 tokens/s, pooled over the nine requests. Temperatures are zero and the requested effort is low. Each 160-token response contributes 159 intervals between the first and last content or reasoning event. GB10-004 scripts/20-* and 21-verify.py give the prior exact controls and audit. Keep all comparisons within a protocol.

The [second suite](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/blob/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/bench/bench_inkling.py) has five questions in each of eight categories. Use [00-source.sh](../scripts/00-source.sh) and [01-types.py](../scripts/01-types.py). SHA-256 28d851adc27b96b20fccb2d8b94cd7fde7a2852ef9aab10483509cbd0c64c8b9 matches GitHub blob 32f4da74d11b9924a7ef5e95c90fb45358fd0d34. [00-source.txt](../scripts/00-source.txt) contains hashes and character counts for the individual prompts. The local copy in scripts/sources is read as syntax. Only literal strings, named constants, and string additions needed by those prompts are interpreted. We do not execute foreign graders or any generated code. This experiment measures timing and within-engine equality. It cannot report test pass rates on the coding answers.

Use the request shape from the public test, with the server launched at reasoning effort none. Two 16-token warmups precede the 40 recorded requests. Keep token limit 1024, temperature 0, stream usage enabled, and template flags `enable_thinking=false` and `reasoning_effort="none"`. For each completion subtract the first nonempty timestamp from the end time at [DONE], divide the completion count minus one by that duration in seconds and round the rate to one decimal. Find the median of each set of five. Average the eight medians with equal weights.

| Public rate, tokens/s | Coding | Math | JSON | HTML | Prose | Narrative | Summary | Counting | Mean from printed medians |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| TensorFold DSpark | 68.8 | 67.5 | 74.2 | 72.3 | 57.7 | 52.7 | 61.3 | 90.9 | 68.175 |
| vLLM DFlash2 | 94.6 | 82.2 | 91.2 | 83.9 | 73.0 | 71.8 | 77.0 | 131.7 | 88.175 |
| TensorFold DFlash2 | 99.4 | 109.1 | 114.0 | 98.7 | 90.8 | 91.9 | 88.2 | 152.2 | 105.5375 |

[Source table](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/blob/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/README.md) at blob 6943c025bb75552f0cac9503480e6302d49ccb37. The recomputed averages round to the authors' 68.2, 88.2 and 105.5. This configuration reserves 262K × 8, compared with 32K × 1 here. Input and generation lengths in our runs fit either configuration.

## C02 · 01:22:00–01:26:56 UTC · Native renderer with two exact controls

From the temporary Spark workspace run `bash repo/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/02-types.sh rows plain` then `bash repo/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/02-types.sh rows dspark`. The shared GB10-004 scripts/15-serve.sh provides one server per arm. The Spark tree `rows` uses 1017fb0. Each process reports the model and executable hashes and current GPU sample. The first arm ended at 01:25:01, which is when the second began. Raw [plain](../scripts/02-plain.txt) and [DSpark](../scripts/02-dspark.txt) rows include every response digest and event timestamp. Run `python3 scripts/03-summary.py` from the ticket to reproduce [03-summary.txt](../scripts/03-summary.txt). It verifies all clock arithmetic, ordered prompt hashes, response hashes including the reasoning separator, finish reasons and usage.

| Native rate, tokens/s | Coding | Math | JSON | HTML | Prose | Narrative | Summary | Counting | Mean of medians |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Plain | 47.7 | 47.4 | 46.8 | 47.3 | 47.7 | 47.6 | 46.6 | 47.7 | 47.35 |
| DSpark | 127.3 | 89.9 | 104.2 | 109.7 | 57.0 | 53.0 | 66.7 | 98.3 | 88.2625 |

All 40 responses match, 7773 tokens in each arm. No cached prompt tokens and all finish reasons are stop. Pooled request medians are 47.45 and 90.25, which differ from the required category aggregate. TTFT medians in milliseconds are 150.9959525 and 153.1401615. DSpark logged 2543 rounds, 9983 checked guesses, 5323 accepted and 94582.4 ms in verification. Those counts include work in truncated final blocks. The directly measured visible progress after the first token is (7773 − 40) / 2543 = 3.0408965788438853.

All local reasoning fields were empty. At effort 0 `crates/serve/src/lib.rs::render_chat_inkling_effort` inserts a fixed short thought and opens the answer. The public client's documentation describes reasoning output even at zero and some responses that reach the token limit. Median lengths here for prose and narrative were 175 and 261 tokens. A single matched public request body does not guarantee equality of input IDs. Comparing these numbers requires this caveat.

## C03 · 02:03:33–02:05:21 UTC · Full DFlash2 release

Use the same working directory and `bash repo/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/02-types.sh df-final df2`. This is the 1d37473 native release with Inco weights, `--draft` and a complete draft head. [Raw rows](../scripts/02-df2.txt) include both warmups. From the ticket, `python3 scripts/03-summary.py 02-plain.txt 02-dspark.txt 02-df2.txt` reproduces [05-all.txt](../scripts/05-all.txt). The result compares all 40 requests to C02 by ordered prompt hash, response digest, finish and usage.

| Tokens/s | Coding | Math | JSON | HTML | Prose | Narrative | Summary | Counting | Mean of medians |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| DFlash2 | 140.6 | 121.7 | 127.3 | 113.2 | 61.5 | 57.6 | 63.5 | 163.3 | 106.0875 |

No differences from plain. The pooled median across requests is 105.85 and the full range is 54.5 to 205.1. Median first event is 153.9329355 ms. All 40 ended with stop. There were 7,773 reported tokens, 7,813 generated including a termination token per request, zero cached prompt tokens and zero reasoning characters. The 1,969 rounds used 85,026.5 ms, 9,160 checked guesses and 5,876 accepted. Mean time is 43.18257998984256 ms per round. Reported progress after the first token is 7,733 / 1,969 = 3.9273743016759775.

## C04 · Recover the second comparison and check the confound

The [source manifest](../scripts/04-sources.txt) was queried with [04-sources.sh](../scripts/04-sources.sh). The second comparison uses the nine [sxuff requests](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2). See GB10-005 for the four alternating native launches and GB10-009 for control results with the same target checkpoint. The 72.396 rounded native DFlash2 median and 83.34324471476256 published reference use low effort and first to last visible event. They do not estimate the quantity in C03.

GB10-009 independently measured a vLLM DFlash2 arm on the 40 questions. The native renderer inserted eight additional input tokens on every question. vLLM counted 23,684 generated tokens and 63,095 reasoning characters. Eleven finished by length. The native renderer generated 7,773 and zero respectively, with no length finishes. The printed TensorFold reference exceeds our prose, narrative and summary medians. Neither 106.0875 vs 105.5375 nor 106.0875 vs the 84.425 local vLLM arm is a controlled comparison of compute speed. The valid improvement in C03 is within the native renderer, whose three arms returned identical output.

## C05 · 02:27:51 UTC · Sensitivity to endpoint and aggregation

Run `python3 scripts/06-clock.py` from the ticket. It uses exactly the same 120 captured responses as C02–03. [Outputs](../scripts/06-clock.txt) include raw values and category medians with the last nonempty delta as endpoint. The pooled ratio sums counts after each first event and divides by the sum of first-to-DONE times. The whole-request rate divides all 7,773 completion tokens by the sum of per-request send-to-DONE durations, excluding process launch, warmup and gaps between requests.

| Native mode | Category DONE | Category last delta | Median over 40 | Pooled ratio | Request seconds | Whole-request tokens/s |
|---|---:|---:|---:|---:|---:|---:|
| Plain | 47.35 | 47.7625 | 47.45 | 47.460817 | 169.246378 | 45.927128 |
| DSpark | 88.2625 | 88.2875 | 90.25 | 81.678191 | 101.023893 | 76.942195 |
| DFlash2 | 106.0875 | 106.2125 | 105.85 | 90.726560 | 91.670158 | 84.793134 |

The 0.125-token/s difference after changing only the DFlash2 timestamp rule is much smaller than the 15.36094 difference after changing only the aggregation. This checks the local collection only. The templates and lengths still need independent control across runtimes.
