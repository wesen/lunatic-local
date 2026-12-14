---
Title: Experiment log and numerical results
Ticket: GB10-007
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
LastUpdated: 2026-12-13T20:47:22.747732438-05:00
WhatFor: ""
WhenToUse: ""
---

# Measuring useful work per round

## W01 · 2026-12-14 01:47:22–01:48:05 UTC · Graph accounting

Use a disposable Spark tree at 1d37473. Compile the CUDA clients as in GB10-005 scripts/11-tests.sh. From the workspace parent run `bash repo/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/00-profile.sh df/target/debug base`. [00-profile.txt](../scripts/00-profile.txt) includes Nsight Systems 2025.3.2, binary hash, 5/5 exact, per-request counts and hashes of the large files. This is a node-level profile. It is separate from the release throughput measurements.

Use `python3 01-extract.py runs/base 01-nodes.json.gz` from the profiling script directory. The query groups GPU kernels by correlation ID and retains the final graphs containing one speculative accept and one DFlash2 path walk. A small SQLite probe on correlation 93160 found 762 nodes, 44 NVFP4 first projections, one selector and a width of two in the final target argmax grid. The verifier log reports 8 + 13 + 35 + 15 + 42 = 113 rounds. In the [extracted archive](../scripts/01-nodes.json.gz) the width histogram matches it, across 86,106 nodes.

Recompute [02-costs.txt](../scripts/02-costs.txt) with `python3 02-nodes.py`. Each graph stores its original start and span and the name, relative start, relative end, grid dimensions, registers and static shared memory of each kernel. Charge an overlap to the earliest-started node and count idle gaps between intervals. This convention follows [sxuff's analysis of programmatic dependent launch](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/tools/kernel_time.py). It provides a consistent partition of time, not an independent measurement of the instructions running during the overlap. A first pass grouped only the single-tile row kernels. The saved script also includes the two-tile versions for widths 12 and 16.

| Width | Graphs | Mean ms | Min–max ms | Expert projection ms |
|---:|---:|---:|---:|---:|
| 2 | 18 | 30.27111 | 29.10243–30.99322 | 13.08854 |
| 3 | 17 | 34.83215 | 33.55773–37.60573 | 17.33938 |
| 4 | 15 | 38.20634 | 35.06502–41.18794 | 20.46215 |
| 5 | 28 | 42.29159 | 38.96531–46.50934 | 24.23623 |
| 6 | 5 | 46.03331 | 42.15642–47.76157 | 27.34541 |
| 7 | 3 | 46.3835 | 43.02742–49.37152 | 27.81120 |
| 8 | 25 | 51.12712 | 46.28544–54.78867 | 31.83496 |
| 12 | 1 | 65.39027 | 65.39027–65.39027 | 44.45910 |
| 16 | 1 | 70.47475 | 70.47475–70.47475 | 48.70877 |

Total span 4677.646144 ms. Per graph mean span 41.39510 ms versus raw sum 42.04253 ms. Counting overlapping launches twice would inflate the sum by 1.564%. The routed projections use 23.23108 ms, full target vocabulary 2.04174, target row projections 6.14019, attention 1.04326, remaining target work 4.03199. The 4.9030037522 ms of drafting starts with tap packing. It includes 2.04450 ms for its output head. Mean gaps are 0.00384 ms. Graph launch and client costs outside the first and last kernel are excluded.

## W02 · 01:51:34–01:53:40 UTC · The proposal at every possible start

Run `bash df/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/03-trace.sh df true` then repeat with `false`. [03-trace.py](../scripts/03-trace.py) temporarily instruments the CLI and runner to call the existing target `step_m1_taps` after every proposal. It records the seven proposals and confidence estimates, all 112 retained candidates, and the sequential target prediction after every anchor. The plain next token becomes the next anchor regardless of whether the proposed token matched it. This supplies positions that would have been skipped during normal speculative generation. An ordinary speculative generation follows each trace and must equal its saved target IDs. The wrapper restores both sources.

[FP8](../scripts/03-fp8.txt) and [BF16](../scripts/03-bf16.txt) differ only in the draft-body option `fp8_mtp`. The target and shared unembedding keep the fast profile. Model-load cost calibration is rerun independently. The 3 original low-effort inputs are copied from the GB10-004 control into [03-prompts.txt](../scripts/03-prompts.txt). The CLI coding fixture uses its normal template and output count. Three additional code, prose and math requests use distinct wording and topics specified in the injector. All 7 × 2 live checks passed. All three original stream digests were reproduced from decoded token IDs. The 6 × 159 + 127 = 1081 proposal positions per arm supply 7567 guesses each, with overlapping contexts. They are not independent statistical samples.

| Input | Live FP8 rounds | Live BF16 rounds | FP8 verification s | BF16 verification s |
|---|---:|---:|---:|---:|
| code | 51 | 51 | 2.177771 | 2.360673 |
| prose | 54 | 53 | 2.310645 | 2.480410 |
| math | 36 | 35 | 1.541739 | 1.626892 |
| CLI | 19 | 18 | 1.009012 | 0.974319 |
| new code | 60 | 61 | 2.586367 | 2.736623 |
| new prose | 56 | 53 | 2.342782 | 2.441090 |
| new math | 33 | 34 | 1.523444 | 1.671409 |

## W03 · 01:54 UTC · Width counterfactual

Run `python3 04-replay.py` to reproduce [04-replay.txt](../scripts/04-replay.txt). The simulator uses W01 mean costs for widths 2–8. For width one it uses the separately observed startup costs, 25.64076 ms for FP8 and 28.132467 ms for BF16. This keeps the same FP8 width costs for both arms except width one, so the BF16 simulated rates are hypothetical comparisons at an equalized cost. It models a last single row using the width-one estimate, excludes suffix lookup, stops at the recorded answer length and charges no launch, streaming or first-draft cost. A width-eight result is for seven learned guesses. The longer suffix extensions are measured separately on the device.

The calibrated path mirrors the existing 10-bin running acceptance counts with prior weight 3.5. A raw path uses the model scores unchanged. An oracle picks the cheapest sequence of verified prefixes after observing the future. Its recurrence at a start is the minimum of the price of each attainable width plus the remaining cost at the next start. The extra top-16 oracle allows any retained candidate to match the target, which would require information unavailable at inference. Both are conditional on this fixed trace and cost model. Neither measures a hardware limit.

| Input | Calibrated | Raw | Always 8 | Best path given actual guesses | Best path given candidate membership |
|---|---:|---:|---:|---:|---:|
| code | 71.967 | 73.769 | 60.174 | 93.128 | 129.598 |
| prose | 73.969 | 70.776 | 63.372 | 93.668 | 118.631 |
| math | 99.252 | 97.121 | 91.935 | 118.246 | 146.520 |
| CLI | 136.554 | 135.175 | 132.499 | 148.453 | 152.853 |

Estimates are tokens/s. W01 has only three width-seven samples and a single width-12 and width-16 sample. The point estimates should not be deployed as constants. The gap between actual and candidate oracles motivates checking selector semantics. None of the fixed widths improves the two difficult public categories consistently.

## W04 · 01:55:14–01:57:06 UTC · Validate the two simplest changes live

Use [05-controls.sh](../scripts/05-controls.sh) with `df/target/debug ref`, then `raw` and `short`. That selects the normal settings, `INK_RAW_SPEC=1` and `INK_NO_W16=1`, respectively. Every launch uses the same development executable and a fresh graph cost calibration. [05-check.txt](../scripts/05-check.txt) comes from GB10-004's 21-verify.py with `ref=...`, `raw=...` and `short=...` arguments. All 27 exact matches, zero prefix cache hits.

| Mode | Median tokens/s | Code | Prose | Math | Rounds | ms/round |
|---|---:|---:|---:|---:|---:|---:|
| [Default](../scripts/05-ref.txt) | 73.372575 | 73.3726 | 70.8870 | 102.0777 | 423 | 42.22128 |
| [Raw](../scripts/05-raw.txt) | 73.777318 | 73.7773 | 65.9886 | 105.7305 | 417 | 43.57890 |
| [No width extension](../scripts/05-short.txt) | 69.489868 | 69.4899 | 67.2491 | 101.9981 | 438 | 42.38767 |

Raw confidence increased total reported verification time from 17,859.6 to 18,172.4 ms and slowed prose. Removing longer suffix extensions increased reported time to 18,565.8 ms. These single-launch results do not justify a global default change. Retain the existing adaptive logic and measure how the value of a proposal changes after reducing its cost in GB10-008.

## W05 · 02:35–02:38 UTC · Visual validation of the time partition

[06-figure.py](../scripts/06-figure.py) reuses `account` from W01 and checks 113 input records against the compressed archive. Matplotlib 3.9.2 produced [the 1700 × 969 plot](../scripts/gb10-007-rounds.png) with nine observed widths. Each center mark is the group mean and each point is an individual graph with a small horizontal displacement to reveal overlap. The extended widths each have one sample. The chart was inspected at its native dimensions and the same bytes were included with the article. No new device executions entered this calculation.
