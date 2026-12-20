---
Title: Implementation guide for evaluating adaptive speculation and expert cost
Ticket: DC-011
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Existing experiment panel
    - Path: repo://crates/cuda/src/host.rs
      Note: Native and expert predictions
    - Path: repo://tools/decoding-compiler/programs/confidence.ts
      Note: Loaded confidence selector
    - Path: repo://ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/01-panel.py
      Note: Pinned Spec-Bench smoke test
ExternalSources: []
Summary: Reproduce the primed HTTP comparison and design held-out experiments on adaptive width selection and per-launch expert costs.
LastUpdated: 2026-12-19T22:52:58.63830142-05:00
WhatFor: Separate equivalent-policy overhead, adaptive speedup and the incremental value of route information on a fixed numerical target.
WhenToUse: Read before extending the panel, selecting workload splits or collecting expert labels for E2 and E3.
---

# Evaluating adaptive speculation and expert cost

When a model verifies several candidate tokens in one forward pass, two quantities determine the resulting throughput. The first is the number of useful outputs the model can commit. The second is the cost of producing them, including work on rejected candidates. A controller that increases the accepted prefix may still reduce throughput if verification becomes sufficiently expensive.

This guide develops two experiments from §§4.4 and 6.3–6.6 of *Compiling the Decoding Round*. **E2** asks how much it costs to express an existing decision as a program, then asks whether a different decision improves throughput over the native controller. **E3** asks whether information about expert use adds value after the controller already knows about confidence, width and recent acceptance. The distinction determines which programs must run on the same requests.

The local HTTP pilot and engine controls below already exist. The held-out evaluations, sequential proposer, per-launch labels and new predictors are proposed DC-011 work. The [ticket index](../index.md) summarizes the current evidence.

## Define what stays fixed

The initial domain is one active slot on a GB10 with fixed Qwen4 target and DFlash2 draft weights, greedy selection, a pinned tokenizer and template, and the same numerical path and stopping rules across arms. An **arm** is one configuration of the engine under test. Only policies that preserve the target model enter this comparison. Changing the weights or rankings of the selected experts changes the computation whose outputs we intend to preserve.

A **round** consumes a known input token, called the anchor, followed by proposed tokens. The target predicts a successor at every row. Compare predictions with consecutive proposals until the first mismatch. If `m` proposals agree, the target can normally produce `m + 1` outputs. The last is the prediction at the mismatch or the extra prediction after complete agreement. The request limit, a stop token or cancellation can shorten the visible result. Count the outputs the service actually commits.

```text
DFlash2 input block
    anchor   d1 d2 d3   d4 d5 d6 d7
    |---- width four --|-- extra --|
    |--------- width eight --------|

decision -> bounded width -> target evaluation
                                   |
                       acceptance and state update
                                   |
                    published tokens and next anchor
```

DC-013 supplies the E1 correctness requirement. Record the reference contract, token IDs, termination boundary, retained state and subsequent reuse outcome. Compare each proposed numerical path and effective shape against that contract. A matching final text can hide differences in tokenization or state. Report the first difference with its round, action, reference prefix and replay inputs. Keep divergent runs visible in the results and withhold an equivalence claim for that arm.

## Read the existing selectors

Begin with `panel` in `crates/cli/src/bin/perf_qwen4_cuda/rounds.rs`. It exercises ordinary generation, native and compiled selection, fixed caps and three adaptive scores on code, records and prose. Follow `generate_pinned` in `crates/cuda/src/qwen4_runner.rs` to the policy selection and inspect `DflashRound` in `crates/cuda/src/host.rs`.

| Entry point | What to inspect |
| --- | --- |
| `DflashRound::choose` | Native rule, generated Rust plan and fixed caps |
| `DflashRound::score` | Cumulative confidence and the repeat-based cost adjustment |
| `DflashRound::adaptive` | Threshold applied to the chosen score |
| `verify_span` | Effective row count before the indexer boundary |
| `programs.select` | Runtime selection at `select_verify_width` |
| `run_df2_round` | Graph key and direct launch fallback |

The native rule prefers an available extension of sixteen or twelve rows. With the ordinary eight-row block, it requests four when the exponential moving average of prior matches is below 2.15 and eight otherwise. The runner updates the average with `0.7 * previous + 0.3 * matched`. These are the existing controller settings. Treat them as fixed baseline parameters. Record available, requested and effective widths independently. For example, the fixed sixteen arm used width eight in 164 of 186 rounds in DC-003's warm panel. It chooses the largest available menu entry within its cap, and a boundary can shorten it further.

To understand confidence, let `p_i` denote the draft confidence for proposal `i`. The current calculation uses the running product `s_i = p_1 ... p_i` as a proxy for the chance of matching through proposal `i`. With four rows the maximum output count is four. The additional possible outputs from eight rows correspond to matching through proposals four, five, six and seven. Their expected contribution under this proxy is the sum of the four corresponding products.

```text
survival = 1
extra = 0
for i in 1 through 7:
    survival = survival * confidence[i]
    if i >= 4:
        extra = extra + survival

if extended inputs are available:
    use the available extension
else:
    compare extra to the current confidence cutoff
```

For illustration, seven confidences equal to 0.9 give `0.9^4 + 0.9^5 + 0.9^6 + 0.9^7 = 2.2563279`. The loaded `tools/decoding-compiler/programs/confidence.ts` requests eight because this exceeds its existing cutoff of about 1.629. This interpretation requires calibration. The model's confidence in a draft token and its probability of matching this particular target are different quantities. Compare the predicted extra contribution with actual matches on tuning data before assigning it a probabilistic meaning.

The `groups.ts` arm uses a different input field. In the runner, `DflashRound::score` counts how many input IDs at indices four through seven repeat an earlier block ID. It divides `extra` by `1 + slope * (repeats - mean_repeats)`. The coefficients live in `crates/cuda/src/host/generated.rs` and are generated through `tools/decoding-compiler/compile.mjs`. Both `Distinct` and `Groups` use this same repeat count with different coefficients. The live program sees an estimate derived from tokens. A claim that actual expert information improved performance requires a stronger control.

## Recompute the HTTP pilot

From the repository root, run the saved reductions. They use only the Python standard library and the local records.

```sh
cd ttmp/2026/12/19/DC-011*/scripts
python3 02-reduce.py pilot.jsonl
python3 02-reduce.py paired.jsonl | diff -u paired.txt -
```

The paired reduction reproduced `paired.txt` with no differences. Read [the runbook](../scripts/00-runbook.md) for the precise build, binary digest, model configuration digests, server invocation and operator socket. The [pinned Spec-Bench input](https://github.com/hemingkx/Spec-Bench/tree/fd2c1cd7d2201ef71db4c5f4e455008f017967bf) contains 480 records. `01-panel.py` checks the file digest, picks the first record for each of 13 raw categories and uses its first turn. Eight categories are MT-Bench subcategories. This sampling overrepresents chat and supplies development data for a workload transfer. The upstream leaderboard has a different experimental configuration.

The driver sends a non-streaming `POST /v1/chat/completions` with temperature zero, seed 42, a maximum of 64 output tokens and reasoning disabled. These settings continue the DC-006 pilot protocol. The timer begins immediately before the HTTP call and ends after JSON parsing. Attachment, inspection and removal occur outside this window. The reducer pairs responses by question and pass, checking a digest of the sorted response message, completion count and finish reason.

The first panel rotated the starting arm across prompts, warmed all arms and reversed their order for the second measured pass. Of 26 requests, the stock controller had 13 full prompt hits while its loaded counterpart had 26. Their apparent 10.29% difference combines selection and prefix reuse. Warming a controller once cannot ensure its cached prompt survives a change of proposer.

The second panel used `--prime`. Each timed request immediately followed an identical request on the same arm. Replacing the loaded attachment after priming reset its counters. Of 312 calls, 156 were measured and all 156 reported a full prompt cache hit. Each arm accounted for 1,456 completion tokens over 26 measurements.

| Arm in `01-panel.py` | Meaning | HTTP tokens/s |
| --- | --- | ---: |
| `plain` | Ordinary proposer | 61.019 |
| `base` | Stock DFlash2 with no program | 105.394 |
| `native` | Loaded native rule with emitted events | 105.387 |
| `eight` | Request eight rows | 101.853 |
| `confidence` | Confidence score | 109.056 |
| `groups` | Repeat-adjusted group score | 109.196 |

The reducer divides total completion tokens by the sum of request durations. For `base`, `1456 / 13.8148` gives approximately 105.394 tokens/s. Relative to that rate, confidence gained 3.47%. To estimate the incremental value of the group adjustment use confidence as the denominator. The resulting `109.196 / 109.056 - 1` is about 0.13%. The ordering reversed between passes. Twelve of 26 decision histograms differed. Equal histograms would still allow different sequences of decisions.

The primed experiment answers a narrow warm-cache question on a shared machine. The message checks all passed. Raw token parity, callback gaps, isolated interpreter overhead and state equivalence remain unmeasured by this driver. The pilot's `native` artifact emits diagnostics, so even the small difference from `base` combines several effects.

## Build the E2 comparison

Freeze a manifest before fitting any score. Pin the source and submodule revisions, build and driver, full weight and tokenizer digests, sampler, prompt rendering, graph and context settings, attachment digests and workload revision. The pilot's configuration digests cannot identify every weight byte. Assign related prompts, variants and turns to one family and divide families into disjoint pilot, tuning and evaluation sets. Preserve the 13 exposed items and their related prompts for development. Record the split in the manifest.

Extend the engine panel for post-prefill timing and use the HTTP driver for end-to-end timing. The panel calls `runner.reset()` and starts its clock before `study_rounds`, so its `ns` includes prefill. Add a timestamp immediately after the prefill output and exclude that output from the decode numerator. Keep the existing `at_ns` callback sequence and distinguish the final stop callback from visible tokens. Preserve the pilot reducer's fixed checks for its archived files. A new experiment should derive expected arms, phases and case counts from its manifest. Extend the DC-012 records with missing timing fields where necessary, using the same request and round identifiers in the two measurements.

1. Compare ordinary generation with native DFlash2. This measures the value of activating speculation under the declared workload.
2. Run each legal fixed cap, native Rust, generated Rust, and an equivalent loaded rule. Check ordered decisions and effective shapes. Compare loaded selection with its emissions disabled, then enabled, so that adding telemetry has a separate measured cost. Use the same feature collection and observation settings when isolating dispatch.
3. Test confidence and the adaptive candidates against native under the same stopping and prefix conditions. Include feature acquisition, any synchronization, publication and state repair in the deployed cost. Include natural clamps and prompts on both sides of the indexer boundary.
4. Run warm and cold prefix conditions separately. For warm measurements, prime the same arm and check reported cache counts. For cold measurements, start each arm from an equivalent empty request cache after warming execution shapes. Keep one resident service per isolated trial and rotate and reverse arm order. Preserve failed and partial calls.

### Sequential lookahead and block verification

[Mamou and colleagues' DISCO study](https://proceedings.mlr.press/v262/mamou24a.html) learns when to stop sequential drafting. The [confidence-threshold heuristic](https://huggingface.co/blog/dynamic_speculation_lookahead) supplies a simpler comparison. In a sequential proposer, stopping can prevent the computation of the next draft token. In DFlash2, `propose_block8_async` has already generated the block when this controller evaluates its width. Choosing four can reduce target verification cost while leaving the initial draft cost intact.

```text
sequential
    draft one -> score -> continue? -> draft one
                             |
                            stop -> verify prefix

DFlash2
    generate block -> score -> verify selected prefix
```

For a direct experiment, add a sequential proposer at the runner's proposal boundary that exposes the current token, per-step confidence and available history after each step. Use the paper's model pairing, training features, labels and evaluation protocol in a separately identified replication. Record its training split, classifier artifact and stopping decisions. Within that backend compare fixed lookahead, a tuned confidence cutoff and the learned classifier. Include the cost of incremental model calls. A statistic trained on already completed DFlash2 blocks can test a block adaptation at lower engineering cost. It cannot answer how much sequential drafting was avoided.

## Build the E3 comparison

A mixture-of-experts layer selects a subset of expert networks for each row. Qwen4's measured path selects eight experts per row. Two launches with equal row counts can distribute their work differently across those experts. For a single layer and launch, define `n_e` as the row assignments to expert `e`. Define `D` as the count of experts with nonzero assignments and `G` as the sum over experts of `ceil(n_e / 8)`. Eight is the group size used by the local route-count kernel. Measure whether these quantities actually predict service cost on this backend.

Suppose a particular expert receives four assignments in each of two independent launches. It contributes one group to each launch, hence two total. Combining its eight assignments before taking the ceiling gives one. Likewise, adding one assignment to an expert already at eight leaves `D` unchanged but raises `G` by one. These examples explain why the launch boundary matters.

```text
decision time                 label available later
ready tokens and history      target route IDs
          |                           |
          v                           v
    causal predictor           counts per launch
          |                           |
    choose width --------------> match by round
                                      |
                              offline calibration
```

Inspect `Q4RouteCountArgs` in `crates/cuda/src/params.rs` and `q4_route_count` in `crates/cuda/cu/inkling2_moe_sm120.cu`. The runner supplies IDs, weights, offsets and row mappings to the probe. The kernel validates assignments and adds hits and groups into per-layer totals. `collect_routes` reads accumulated data at request completion. This already sums groups at the correct boundary but loses individual launch identity. A whole-request total cannot reveal the incremental cost of one proposed suffix.

Extend this existing producer for diagnostic runs. Allocate bounded device storage per request with a separate record for each observed launch, layer and phase. Use stable bindings during graph replay, a device-written sequence index and a visible overflow counter. Save the logical row order needed to compare candidate prefixes, or compute the prefix counts in the probe before the IDs are reused. Transfer the records at request completion to avoid a host synchronization per layer. Reconcile their totals with DC-008's aggregate counters. Under complete capture, each layer's summed assignments must equal eight times its routed row count.

For a common prefix `P` and extension `S`, measure the number of previously unseen experts in `S` and `G(P + S) - G(P)`. Use the same launch to derive prefix labels, then verify against paired executions at both widths since dispatch shape may change. Treat the labels as observations of work. Actual elapsed time still requires measurement. [EcoSpec](https://arxiv.org/html/2607.12696v1) uses incremental expert cost for draft-tree selection. Comparing linear prefixes here tests the marginal-cost idea. Direct replication requires the original tree construction, candidate selection and model setup.

Start with paired four- and eight-row trials from the same saved prefix, ready block and draft state. Rebuild the state from the prefix if the available checkpoint omits draft data. Randomize which width runs first. Fit a predictor of committed outputs and a predictor of total round time from the tuning families. The simplest selection rule chooses the greater predicted output rate. Let `Y4` and `T4` be the estimates at four rows, and `dY` and `dT` the estimated increments at eight. Comparing the two rates by cross multiplication gives the following rule.

```text
if both widths are legal:
    choose eight when dY * T4 > Y4 * dT
    otherwise choose four
else:
    use the common baseline decision
```

When tied, four verifies fewer rows. This rule isolates the effect of the estimated incremental cost. It omits future changes in draft state, so test complete requests after the paired trials. Keep architecture, fitting budget, available widths, batch geometry, context, recent acceptance and confidence fixed. Evaluate these controls on the same held-out requests.

- **No route features.** Establish what the other inputs already predict. Retain the current repeat-count score as a cheap comparator.
- **Causal route features.** Add estimates of distinct experts, previously unseen experts or incremental groups derived only from information available before selection. Charge access to previous completed route summaries to the policy that uses them.
- **Shuffled features.** Permute route features within matched width, context and batch strata. Preserve the cost of gathering them. A retained gain calls the attribution to route identity into question.
- **Dense control.** Repeat the comparison on a separately qualified dense model and proposer with comparable actions. Supply no expert information and measure any benefit from additional control logic. Report within-model changes separately.
- **Offline oracle.** Give the offline scorer observed future labels from paired candidate runs. This estimates the opportunity from better prediction under those recorded states. Keep future information out of all live selectors. Single-round replay alone cannot predict how a changed sequence will alter later states.

## Reduce the results and make a decision

```text
for family in held_out_families:
    for request, seed, cache_mode in frozen_schedule:
        run balanced arms and save actual order
        join output, state, action and timing records
        record any disagreement and missing observations

for each primary workload and cache mode:
    rate = sum(useful_tokens) / sum(measured_seconds)
    gain = candidate_rate / reference_rate - 1
    resample complete families with all paired arms
    recompute rates, paired gain and callback p95
```

Use the pilot to estimate variation between prompts and runs. Choose the number of independent families and repeats by the precision needed to resolve the decision thresholds. Predeclare the interval method and confidence level before inspecting held-out gains. Resample whole paired families so repeated requests on the same text do not inflate the apparent sample size. Measure callback intervals from actual consecutive publication timestamps within each request. Report first-token delay separately. For service latency use a fixed open-loop arrival schedule so a slow response cannot reduce offered load.

Report post-prefill committed tokens/s separately from HTTP usage tokens/s. For equivalent decisions, measure time overhead as `candidate_time / native_time - 1` on equal useful output. Use the proposal's §6.1 thresholds. E2 requires the upper bound on equivalent-policy overhead below 1% and the lower bound on adaptive throughput gain at least 5% over native. E3 requires at least 3% additional throughput over the matched controller without route information. The upper bound on callback p95 regression must stay within 5% for each primary workload. Apply E1 first and report inconclusive intervals explicitly. The archived pilot establishes neither E2 nor E3.

Save the manifest, split, raw records, reduction command, paired estimates, coverage and first disagreements with this ticket. A negative comparison remains informative when it identifies whether the limitation came from prediction, equivalent decisions, feature collection or service costs.

## Later

- Multi-slot trials require independent state qualification and accounting for expert work shared by concurrent requests.
- Cross-device trials require a fresh numerical qualification and cost fit for each hardware configuration.
- Expert ranking or budget interventions change the target and require a separate quality evaluation.
