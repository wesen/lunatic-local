---
Title: Experiment log and numerical results
Ticket: GB10-041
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
LastUpdated: 2026-12-14T12:43:17.335093506-05:00
WhatFor: ""
WhenToUse: ""
---

## D01 · 2026-12-14 17:42–17:44 UTC · Register a width decision

Scope is one GPU and one sampled Qwen4 sequence with seven proposals, outside the one irregular transition step and outside the 12/16-row history extensions. The current rule uses an exponential moving average of accepted proposals initialized at 3.5, with 0.7 retained after each step. It prefers width four when that value is below 2.15, width eight otherwise. The [NInfer controller](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/controller.cpp#L51-L90) considers confidence conditional on the current proposal path. Our CUDA selector already has an optional `confidences` output for its 16 rescored candidates. The single-sequence launcher leaves it null.

From the checkout run `python3 ttmp/2026/12/14/GB10-041--use-current-draft-confidence-to-select-qwen4-verification-width-on-gb10/scripts/00-model.py`. [Costs](../scripts/00-costs.txt) are the medians of the seven within-prompt median dense graph spans observed at both widths in GB10-028. Width 4 costs 24.6492 ms and width 8 costs 29.72104 ms, a 1.205760836 ratio. This avoids weighting one width toward those prompts for which the original policy chose it more often. It omits untraced runtime and models the long-context cost imperfectly.

[00-model.py](../scripts/00-model.py) reuses GB10-034's trace integrity checks. For an eight-wide round producing n IDs, the shorter round would return min(n,4) at the same starting position. Candidate observations beyond a rejection are censored. Use only the recorded accepted length and the current confidence scores. Omit the final possibly truncated round of each request. Fit once on the first seed and score without retuning on the second and longer third seed. For each position j compute the conditional mass p[j] of the best rescored candidate relative to the top sixteen. The signals are the probability of accepting the fourth proposal under the product model, the sum of those survival products for positions four through seven, and the original acceptance average. Sweep distinct observed scores as thresholds, treating ties as a group. The objective is total delivered positions divided by modeled total milliseconds at observed starts. Use fixed widths and the current gate as controls. A choice based on the actual produced count is a diagnostic only. Shortening a round would change the next starting position. This offline estimate therefore needs a real replay. The NumPy probe reproduced the optimum for a tied-score example and preferred four when no row yielded extra progress.

## D02 · 17:44–17:46 UTC · Expose the actual width histogram

The native runner already accumulates `CudaSpecStats`. The existing diagnostic `INK_LOG_SPEC` is used by Inkling. The new single-slot Qwen4 exit reports each width count, total rounds, drafted positions, raw accepted proposals, output delivered to the sink including the anchor, prefill milliseconds and verification milliseconds. Stop and cap now exit through the same accounting. Ordinary decoding after a near-capacity speculative prefix stays separate. Timing begins after the initial proposal and ends before printing. GPU proposal counts can exceed visible output at a truncated last round.

The [device probe](../scripts/01-probe.sh) stages the GB10-033 fixed request driver and GB10-024 build injection in a dedicated `observe41` tree. Run `bash observe41/ttmp/2026/12/14/GB10-041--use-current-draft-confidence-to-select-qwen4-verification-width-on-gb10/scripts/01-probe.sh observe41` from the Spark parent. Compare ordinary, logging disabled and logging enabled on the same four classes (AIME, code, prose, structured) at the existing 128-token smoke length plus warmup. [01-check.py](../scripts/01-check.py) reconciles counters against each direct result and compares all IDs. `rustfmt +1.90.0 --edition 2021 --emit stdout` parsed the launcher, `bash -n` passed and the [parser check](../scripts/01-host.txt) counted a truncated block while rejecting an inconsistent histogram.

## D03. Hold out two partitions for confidence prediction

At 18:29 UTC run from the project root `python3 "$D/scripts/00-model.py" ttmp/2026/12/14/GB10-034--couple-qwen4-draft-proposals-to-the-target-sampler-on-gb10/scripts/00-record.txt >"$D/scripts/00-results.txt"`. The [full results](../scripts/00-results.txt) use measured paired costs from GB10-028 (24.6492 ms for four rows and 29.72104 for eight). The estimator chose 1.6287028789520264 for the sum of the survival probabilities at proposal positions 4 through 7. The fit threshold for reaching the fourth alone was 0.5082926750183105. The historical-progress baseline uses the existing 2.15. A refit of that baseline yielded 1.832656584701585. Omit one last block per request and 13 transition blocks from beyond. These rates assume fixed starting positions and costs.

| Partition | Eligible | All 4 | All 8 | Historical | Fitted history | Reach fourth | Extra progress | Perfect foresight |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fit | 5,294 | 90.442 | 96.388 | 102.966 | 103.500 | 107.400 | 107.531 | 111.269 |
| test | 5,216 | 90.721 | 95.914 | 103.093 | 103.151 | 107.053 | 107.112 | 110.890 |
| beyond | 7,584 | 90.874 | 94.994 | 100.755 | 101.081 | 104.923 | 104.714 | 109.772 |

Use the extra-progress decision selected on fit. The two holdouts project +3.90% and +3.93% over the deployed history estimate. The model has no cost for collecting confidence. It also retains the boundaries of a width-eight run and cannot claim a speedup. A release trial must include the cost of the confidence output, graph replay, revised starting points and any changes to 16-row extensions.

## D04 · 22:04:09–22:05:50 UTC · Reconcile counters with emitted tokens

The [development probe](../scripts/01-probe.sh) on the pre-rebase observe41 tree used the GB10-033 cases and seed index 0. Run `python3 "$D/scripts/01-check.py" "$D/scripts/01-probe.txt" >"$D/scripts/01-summary.txt"` from the repository root. The [three modes](../scripts/01-probe.txt) compare ordinary decode, DFlash2 with diagnostics off and DFlash2 with diagnostics enabled. All five prompts match in token IDs and stop decisions across all three. Only the enabled speculative path logged counters.

| Prompt | Sink calls | Rounds | Drafted | Accepted | Extra positions | Width × rounds |
|---|---:|---:|---:|---:|---:|---|
| Warm-up | 3 | 1 | 7 | 3 | 2 | 8×1 |
| AIME 01 | 128 | 29 | 211 | 100 | 2 | 4×5, 8×20, 12×1, 16×3 |
| Python | 128 | 49 | 199 | 81 | 3 | 4×38, 8×10, 16×1 |
| Chinese dialogue | 128 | 92 | 292 | 35 | 0 | 4×88, 8×4 |
| Structured | 128 | 21 | 227 | 107 | 1 | 8×11, 16×10 |

Every histogram reproduced the runner's exact number of rounds and proposals. Extra positions are accepted plus rounds minus sink calls plus one, since prefill supplies the first decision and the sink can stop during a round. [Reduced counts](../scripts/01-summary.txt) exclude neither these end effects nor the warm-up. The release test will time delivered intervals and separate warm-up. Diagnostics did not change the counters in this probe.

## D05 · 22:15–22:19 UTC · Freeze the live rule and the comparison

Use a fresh `git archive c5279e1 Cargo.toml Cargo.lock README.md crates` extracted into `width41`. Its `.probe-root` contains the full SHA. Keep the GB10-022 inputs, GB10-024 builder and GB10-033 driver under `repo` alongside it. The [patch](../scripts/02-candidate.py) changes the initial proposal and the graph-captured proposal. Both receive one mapped array of seven floats. The device already supports writing these values. The CPU reads them after the same synchronization as the tokens. The test changes only the fallback between four and eight rows. History extensions, the context boundary, seeds, target distribution and acceptance code remain unchanged.

```bash
D=ttmp/2026/12/14/GB10-041--use-current-draft-confidence-to-select-qwen4-verification-width-on-gb10
d=width41/$D/scripts
bash "$d/02-build.sh" width41 "$D"
for s in cross short long
do
    bash "$d/03-panel.sh" width41 "$D" "$s"
done
```

The [builder](../scripts/02-build.sh) compiles release binaries before and after the patch. The [panel](../scripts/03-panel.sh) runs a warmup in every new process. Cross uses the D04 four examples with seed index 1, in ordinary, control and candidate order. Short uses all 15 public prompts with a 1,024 cap. Long uses the two GB10-033 long prompts with a 16,384 cap. Both timed panels use control → candidate → candidate → control at seed index 1. The same seed index as the earlier short holdout permits a direct check of the projection. Its outcomes played no role in selecting the threshold. The long continuation extends beyond the screen. All runs set the 131,072 context, 4,096 prompt chunk, temperature 0.6, top-k 20, top-p 0.95 and presence penalty 1. Only the 16 draft candidates enter confidence.

A local archive of the CUDA crate passed both Rust parser checks and both shell syntax checks [here](../scripts/02-local.txt). Run `python3 "$D/scripts/03-compare.py"` from the local repository root. The [reducer](../scripts/03-compare.py) recovered the D04 control, detected a changed token at index seven, and rejected incomplete and inconsistent arms in [the test](../scripts/03-probe.txt). It shares the GB10-033 trajectory checks, counters from D04 and the GB10-033 definition of delivered intervals per second. It reports mismatches separately so the first wrong token survives analysis. They disqualify a performance win.

Queued `gb41-build`, `gb41-cross`, `gb41-short` and `gb41-long` after `gb40-pairs`. Save their stdout and stderr under the ticket and supply the three panel paths to the reducer. GB10-034 reuses the same harness for another intervention. No generated weights, binaries or temporary source copies enter the public archive.
