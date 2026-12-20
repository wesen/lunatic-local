---
Title: Measuring the value of expert history in adaptive verification
Ticket: DC-011
Status: active
Topics:
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "A fitted width rule improved held-out HTTP throughput by 4.25%. Adding preceding expert counts reduced it by 1.52%."
WhatFor: "Check the actual scope of the E2 and E3 results."
WhenToUse: "Read after the paired benchmark protocol."
---

# Measuring the value of expert history in adaptive verification

For the measured Qwen4 DFlash2 requests, a width selector using confidence, position, previous width and recent acceptance produced 115.58 HTTP completion tokens per second. The native controller produced 110.87. The resulting 4.25% difference is below the proposal's 5% adoption target. The estimated interval includes both smaller improvements and improvements above 5%.

Adding the preceding expert footprint reduced the rate to 113.83 tokens per second. It changed the ordered width schedule on six of 26 measured requests relative to the simpler fitted rule. A control trained on shuffled route features lost a similar amount. On this workload the additional observation did not establish incremental value.

## Scope and integrity

The engine was built from `65568f6` on the GB10 with driver 580.178.04. The [probe manifest](probe-manifest.json) and [evaluation manifest](evaluate-manifest.json) agree on the executable, Qwen4 target, DFlash2 draft, tokenizer, fixed programs and workload schedule. The server used one slot, a 4,096-token context and prefill chunks of 512, on loopback port 18764 with operator socket `private/operator11d.sock`. The setup used greedy generation, seed 42, reasoning disabled and a limit of 64 outputs.

All 364 measured requests had full prompt hits following the same-arm prime. The operators reported the expected number of invocations, including the state update after each round for the fitted controls. Every arm produced 1,554 tokens over 26 requests. Four requests per arm ended at a stop and 22 at the length limit. The raw delivered sequences, response text digests, completion counts and finish reasons agreed with ordinary generation on every paired request. All measured HTTP intervals together lasted 207.44 seconds, excluding priming, operator control and draining.

The observed agreement is specific to the [frozen first turns](schedule.json). It leaves the earlier DC-013 cross-prefill mismatch unresolved. The trial cannot establish general state equivalence.

## The measured comparison

The table separates three quantities. HTTP throughput includes the streamed client request through completion. Decode throughput covers the intervals between first and last server sends, excluding the first token from the numerator. The p95 is the nearest-rank 95th percentile of consecutive server send intervals within each request. Rates are pooled across both orders.

| Arm | HTTP tok/s | Decode tok/s | Send p95 ms |
| --- | ---: | ---: | ---: |
| Ordinary | 60.62 | 60.08 | 17.86 |
| Native | 110.87 | 110.64 | 28.91 |
| Generated plan via selector | 111.22 | 110.94 | 28.86 |
| Loaded equivalent | 111.21 | 110.87 | 28.85 |
| Loaded with events | 111.22 | 110.87 | 28.84 |
| Cap four | 106.12 | 105.73 | 24.45 |
| Cap eight | 108.16 | 107.91 | 28.91 |
| Cap twelve | 108.25 | 108.08 | 29.29 |
| Cap sixteen | 108.03 | 107.78 | 29.20 |
| Accumulated confidence | 113.17 | 112.97 | 28.11 |
| Minimum confidence | 114.28 | 114.23 | 28.50 |
| Fitted without routes | 115.58 | 115.53 | 28.41 |
| Fitted with preceding footprint | 113.83 | 113.63 | 29.06 |
| Fitted on shuffled footprints | 113.51 | 113.37 | 29.02 |

### E2 policy cost and adaptation

Native, generated, loaded and emitting selectors made the same ordered width choices on all 26 requests. Each processed 536 rounds. The loaded equivalent spent approximately 80 ns per round in the interpreter. With one diagnostic event per round the corresponding figure was 302 ns. Their HTTP time differences against native were −0.30% and −0.32%. The upper ends of the paired 95% intervals were +0.12% and +0.59%. These observations are consistent with the proposed under-1% overhead bound on this comparison. All variants shared an active recorder.

The fitted controller without routes improved decode throughput by 4.42% with a paired 95% interval from 1.04% to 8.47%. HTTP throughput improved by 4.25% with an interval from 0.95% to 8.17%. The aggregate callback p95 decreased 1.71%, yet the writing example regressed 8.90%. That single question cannot characterize a writing population. It illustrates why the per-workload tail requirement cannot be inferred from the pooled p95.

The minimum-confidence rule used a cutoff of 0.529802143573761 fitted on tuning requests. Its HTTP gain was 3.07% with a paired interval from 0.16% to 6.67%. DFlash2 had already generated every proposal when that rule ran. This measures a verification-width adaptation of dynamic lookahead. It cannot establish the benefit of stopping a sequential draft model early.

### E3 marginal information

The relevant comparison uses the fitted controller without route observations as the denominator. The preceding-footprint controller lost 1.52% HTTP throughput with a paired interval from −1.90% to −1.16%. Post-first-send throughput fell 1.64% and the callback p95 rose 2.26%. The shuffled training control lost 1.80% HTTP throughput with an interval from −2.32% to −1.24%.

These three controllers each ran 514 rounds. The no-route policy used 300 widths of four, 184 of eight, six of twelve and 24 of sixteen. The causal route variant shifted just two counts from four to eight. The shuffled variant exactly matched the no-route histogram but changed six ordered schedules. Execution and feature collection affect the measured differences together. The experiment does not isolate the cost of any one kernel.

The paired probes allow a separate retrospective analysis. From 233 common positions in the held-out split, the reducer excluded 13 with another shape and retained 220. Both histories at one anchor share the observed outcomes. This gives 440 feature views. Their predicted rates use round timings only.

| Available information | Replayed tok/s | Choices differing from no-route |
| --- | ---: | ---: |
| No routes | 105.77 | 0 |
| Previous footprint | 105.70 | 3 |
| Shuffled training | 105.81 | 3 |
| Future absolute footprint | 105.96 | 22 |
| Future marginal footprint | 106.59 | 32 |

The future marginal observation changed 32 decisions and improved this replay by approximately 0.78%. The fitted oracle estimates a particular predictor’s performance. It does not bound all possible policies. The future label is inaccessible at decision time. The measurement uses recorded states and omits the downstream effects of a new sequence of decisions. It supplies weak motivation for building a more expensive predictor of that particular feature on this workload.

## Reproduction and decision

Use [the protocol](03-protocol.md) for the design and [report.json](report.json) for every relative rate, interval, width count and per-question result. From the ticket scripts directory the following commands repeat the checks on the archived [probes](probes.jsonl) and [evaluation](evaluations.jsonl).

```sh
python3 -B test_paired.py
python3 -B paired.py report . | diff -u report.json -
```

The uncertainty calculation draws 3,900 paired bootstrap replicates over the 13 held-out question families. Two passes per question expose ordering effects and remain together during resampling. There is a single first turn per raw category, warm prefixes only, and no independent hardware replication in this comparison. The measured performance does not justify promotion under either E2 or E3. Retain the loaded equivalent as a control for subsequent experiments.
