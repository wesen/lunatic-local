---
Title: Experiment log and numerical results
Ticket: GB10-033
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
LastUpdated: 2026-12-14T11:34:43.474573386-05:00
WhatFor: ""
WhenToUse: ""
---

## V01. Trace every consumer of the dynamic tail

On 2026-12-14, start at `397a5f5fe026fb2c76f4d1668ebb2db0c6d9e87a`. `crates/cuda/src/qwen4_dflash2.rs` had SHA-256 `fa2fe23d83d60d8a4df82917edb8c7c60e09fe1b13927c9049ac59c73ef9bedf`. `Qwen4DFlash2::load` constructed 36,864 prior tokens and uploaded their IDs with 4,096 zero placeholders. It gathered nine chunks of 4,096 codes and scales. The allocations for the remaining rows used `DeviceBuffer::alloc` in `runtime.rs`, a call to `cuMemAlloc_v2` without a fill. `prefill_slot` called `note_tokens_async` once per prompt. There was no call on accepted output. The number of untouched rows on the first request with \(p\) prompt tokens was at least \(\max(4096-p,0)\). With 150 tokens the lower bound is 3,946.

The projection in `propose_block8_batch_async` and the selector in `crates/cuda/cu/qwen4_dflash2.cu` use the entire width when the ID pointer is nonzero. A token ID of zero is itself a valid entry. The reported defect is missing initialization and an ambiguous identity at these rows. The observation does not establish that a garbage value won any measured top-k. The earlier speed data remain observations of the archived builds.

## V02. Exercise the rank partition on the host

The first implementation is `5fc77bcf875fa8733fe9944b3f071f088ec72f05`. Run `bash "$D/scripts/00-host.sh"` from the repository root with `D` set to this ticket. `00-host.txt` contains the SHA, toolchain and test output. A standalone rustc 1.90 test of the exact production order statistic and test body passed, one test and zero failures. The fixture has a pinned zero and the smallest eligible domain, 40,961 tokens. With distinct scores it checks the exact sorted 36,864 IDs, then the 4,096 spare IDs in replacement order. With all scores equal it checks that all 40,960 projected identities differ. The loader still enforces the original vocabulary size condition. The fixed Inkling vector has no ring. The original gather kernel writes the IDs along with the codes and scales.

## V03. Register the GPU comparison before looking at timings

`bash "$D/scripts/01-local.sh"` materialized the 16 cases from the pinned GB10-022 input SHA, validated their roles, parsed all five temporary Rust overlays and the injected benchmark using rustfmt. See `01-parse.txt`. Input bytes stay outside Git and can be regenerated with GB10-022 `01-inputs.py`. The CLI dependencies already include the native chat renderer. The fixture writer supplies each argument as a separate UTF-8 file so no new Rust JSON dependency is needed.

Prepare a disposable GB10-002 `01-tree.sh vocab33` tree with the `5fc77bc` source overlay. Put `git show 397a5f5:crates/cuda/src/qwen4_dflash2.rs` in `vocab33/crates/cuda/src/qwen4_dflash2.rs.33base`. Copy GB10-024 `scripts/00-build.sh`, GB10-022 `scripts/inputs.json` and this ticket's scripts to the same paths in the tree. Run `bash vocab33/$D/scripts/01-matrix.sh vocab33` from its parent. Queued in `gb33-matrix` at 16:43 UTC after GB10-022, 031, 032, 015 and 017. No timing available at registration.

| Arm | Projection | Feedback |
| --- | ---: | --- |
| base | 36,864 populated + 4,096 reserved | Prompt |
| fill | 40,960 populated | Prompt |
| feedback | 40,960 populated | Prompt and emitted IDs |
| large | 61,440 populated | Prompt |
| combined | 61,440 populated | Prompt and emitted IDs |
| full | Full target head via `Q4_NO_SHORTLIST=1` | None |
| fill--no-draft | Ordinary target with `--no-draft` | None |
| fill repeated | 40,960 populated | Prompt |

The 61,440-row variant matches the prior total measured for Inkling in GB10-008. The screen uses the first 512 output tokens, matching the earlier GB10-030 short controls and staying in the short QSA regime. Each process gets the same eight-token warmup, first public seed, temperature 0.6, top-k 20, top-p 0.95, min-p 0 and presence penalty 1.0, one request from each of the 15 public tasks. `01-inspect.rs` compares all **populated** rows to the actual target FP8 bytes and four scale bytes on the host before timing. It never copies uninitialized codes or scales from the original. Record generated IDs, terminating token, prefix IDs, rounds, accepted count, drafted count, prefill, verification and overall seconds. The first and last fill runs bound order drift. A single screen is diagnostic. Confirm a winning candidate in an interleaved release comparison before selecting a performance default.

## V04 · 2026-12-14 17:19–17:22 UTC · Freeze vocabulary coverage accounting

[02-analyze.py](../scripts/02-analyze.py) expects `python3 02-analyze.py 01-matrix.txt.gz` in this ticket's scripts directory. It reads `CHECKED`, `PRIOR`, `BEGINROW`, `METRIC`, `PROMPT` and `OUTPUT`. The byte comparisons occur in `01-inspect.rs` before timing. The reducer requires the same inputs, sampler seed, limit and prompt token IDs in all arms and compares complete output IDs including the stop token with the ordinary target. It reports the first differing zero-based position, with −1 for equality. Warmup initializes the vocabulary state but contributes neither times nor scored positions. `normalize_qwen4_effort` canonicalizes `none` and `off` to the same prompt.

The coverage denominator is the ordinary target's visible tokens after the first. The target samples that first token at prefill. For the prompt-only configurations, simulate permanent entries and the FIFO ring across the warmup and all 15 requests. `Qwen4DFlash2::reset` clears K and V while the vocabulary remains populated. Missing tokens therefore depend on order. Count the target positions outside this set, and separately those among them that have already appeared in this output. The latter is an optimistic upper bound on direct repeat opportunities within that request if feedback were immediate, unconstrained and other predictions stayed fixed. The actual feedback arm runs a graph ahead, can evict rows, and can retain rows from earlier outputs. These counts do not estimate accepted tokens per round.

A [small trace](../scripts/02-probe.py) exercises first and last mismatches, warmup and cross-request replacement. `python3 02-probe.py` gave [four misses and two repeated positions](../scripts/02-probe.txt) among six positions after the first, as calculated by hand. The two rounds in the synthetic example produced 3.0 tokens each at 20.0 ms, with four accepted of 14 drafted. This is an accounting probe only.

## V05 · 18:01:59–18:17:04 UTC · Compare target IDs and proposal coverage

The tmux job `gb33-matrix` returned 0. [Original output](../scripts/01-matrix.txt.gz) uncompressed SHA-256 `0b51cb9297d0517cb92cf869d6c83257e80677ba5ae83783ea3512389e44aec1` matched on both machines (771 lines, 2,465,280 bytes). Reproduce the [results](../scripts/02-summary.txt) via `python3 02-analyze.py 01-matrix.txt.gz >02-summary.txt` from this ticket's scripts folder. The GPU inspection validated every ID, FP8 weight and FP32 scale in all initialized rows. The old build could only check the 36,864 initialized rows. The two repaired sizes checked 40,960 and 61,440 respectively. All seven speculative processes matched the ordinary target on all 15 measured requests at 512 tokens each.

| Mode | Wall s | Completion/s | Verify s | Rounds | Acceptance | Mean ms/round |
|---|---:|---:|---:|---:|---:|---:|
| Original | 118.599967 | 64.7555 | 109.591166 | 2,895 | 36.2778% | 37.85533 |
| Fill | 78.951634 | 97.2747 | 76.886166 | 2,861 | 36.5621% | 26.87388 |
| Feedback | 76.553964 | 100.3214 | 74.517076 | 2,669 | 38.6854% | 27.91947 |
| Large | 76.593566 | 100.2695 | 74.535063 | 2,739 | 37.5464% | 27.21251 |
| Combined | 71.998919 | 106.6683 | 69.960891 | 2,589 | 39.3536% | 27.02236 |
| Full vocabulary | 76.093772 | 100.9281 | 74.011503 | 2,435 | 41.2174% | 30.39487 |
| No draft | 136.759191 | 56.1571 | 134.730741 | 0 | — | — |
| Fill again | 78.955323 | 97.2702 | 76.880027 | 2,861 | 36.5621% | 26.87173 |

The original process took 53.29142 ms per round on the first AIME #1 and 43.65699 on #15. No repeat identifies how much of that cost was machine state, first-use overhead or the defective rows. The speedup claim uses the two initialized controls instead. Excluding prefill, 7,665 delivered intervals divided by verification time yielded 99.6968/s across those two controls and 109.5612/s for the single combined run. Per complete request time the combined mode improved by 9.66%. It executed 272 fewer rounds than either control, a 9.51% reduction. The full-vocabulary mode needed even fewer rounds but lost on time per round.

| Three 512-token requests per class | Initialized completion/s | Combined completion/s |
|---|---:|---:|
| Math | 147.3367 | 152.0514 |
| Code | 109.9580 | 127.8435 |
| Story | 59.3698 | 64.5723 |
| Translation | 85.0178 | 96.9720 |
| Structured | 144.6462 | 149.7736 |

Relative to ordinary output, 1,402 / 7,665 intervals were missing from the initialized prompt-only set and 1,151 from the larger prompt-only set. In the larger case 252 of the missing positions had already occurred in the output. This supports testing both interventions together. It does not quantify the contribution from future draft prefixes after an early match changes. These rates are one development experiment. A 512-token math prefix does not measure late math performance.

## V06 · 18:17–18:21 UTC · Build one larger native policy and register the release comparisons

Commit `738b1c0` selects 57,344 static rows plus 4,096 dynamic rows for single-slot SM121a when the eligible Qwen vocabulary can supply that many plus one. The draft projection gains 20,480 rows. Additional GPU storage is 20,480 × (2,048 FP8 codes + 4 bytes for a scale + 4 for an ID + 7 × 4 for logit rows) = 42,680,320 bytes, or 40.703125 MiB. The dynamic position now follows the actual static length. The caller of `note_tokens_async` inserts the anchor, and after each continuing block inserts only the tokens that the sink has consumed. A graph has already prepared the next proposal, so the update can first influence the one after that. The algorithm uses the existing ring, rank score, upload kernel and CUDA stream. Fixed Inkling priors have no dynamic ring. The host [test](../scripts/03-host.txt) passed for both permitted sizes and tied scores.

The clean Spark tree `release33` uses `3b3fc97` with the 42 changed crate files through `738b1c0`. I copied the release target cache from `stride30` into its new target folder with `cp -a`. Both original and copy had service hash `d529510e4a101d07b06d633d7a8a8b72235d975d3c93f00d7adc3a713fc94ba8` before the fresh builds. Cache reuse is optional. From the checkout prepare the two baseline files below and place them at the matching ticket path. Supply the pinned inputs from GB10-022, the build harness from GB10-024 and the scripts from this ticket.

```sh
d=ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts
mkdir -p "$d/.fixture-test/u33"
for file in qwen4_runner.rs qwen4_dflash2.rs; do
    git show "3a33c26:crates/cuda/src/$file" >"$d/.fixture-test/u33/$file"
done
```

The [paired build](../scripts/03-release.sh) ran in tmux at 18:19:50 UTC, overlapping the diagnostic GB10-034 capture. Only CPU compilation and the device-independent order-statistic test overlapped the capture. The latter's timings are excluded from performance claims. Run `bash release33/"$d"/03-release.sh release33 >gb33-release.log 2>&1` and save the child status to `gb33-release.rc`. [04-heldout.sh](../scripts/04-heldout.sh) with `short` or `long` runs each binary twice in ABBA order. Use source seed index 1 for both. Short runs take a 1,024-token prefix of every fixture, matching GB10-034's holdout. Long runs use the two most expensive fixtures at 16,384 generated tokens. The latter covers double the 8,192-token point where 2,048 complete four-token pools exist. Keep the full public context size of 131,072 so the indexer sees the same configured capacity. These are separate from the full public run.

The [comparison](../scripts/04-compare.py) requires every warmup, prompt, output, seed and stop to agree. A [probe](../scripts/04-probe.py) reused the combined development record twice for parser testing. It recovered the known timing ratios, then rejected a changed first ID in #1. Its [output](../scripts/04-probe.txt) is not an additional measurement.

## V07. Identify the release pair before measuring

The [release build record](../scripts/03-release.txt) spans 18:19:54–18:52:03 UTC and contains the control and candidate server digests `e98c7d5d961522ef6e30eeecac9f31a58c73f60b25cf40b0edae0f836edd73bd` and `a24617c489f2cc18f60129d495cca5c26716ce8698d5e3146fe9554627279b9a`. The adapted direct probe begins `3c185865`. Both executables are stored in the isolated `release33` working tree. Keep these paired measurements distinct from any run after integrating the upstream 0.4.7 changes in GB10-050.

## V08 · 22:35:47–22:46:01 UTC · Measure second-seed short release trajectories

Run `bash release33/"$d"/04-heldout.sh short` from the Spark parent using the binaries in V07. Collect and compress via `gzip -n 04-short.txt`. From the scripts folder run `python3 04-compare.py 04-short.txt.gz >04-short-summary.txt`. The [raw data](../scripts/04-short.txt.gz) and [reduction](../scripts/04-short-summary.txt) include every prompt, seed, limit, output and stop. All three other arms matched A1 on the warmup and 15 measured requests. All four produced 14,931 tokens, or 14,916 decode intervals after charging the initial decision to prefill for each request.

| Order | Policy | Wall seconds | Loop seconds | Rounds | Accepted / drafted |
|---|---|---:|---:|---:|---:|
| A1 | fill | 156.481378 | 153.527373 | 5,406 | 9,554 / 26,270 |
| B1 | adapt | 135.685202 | 133.652642 | 4,778 | 10,183 / 25,298 |
| B2 | adapt | 132.267173 | 130.231419 | 4,778 | 10,183 / 25,298 |
| A2 | fill | 145.053582 | 143.016796 | 5,406 | 9,554 / 26,270 |

The paired wall-rate changes were +15.326782% and +9.667107%. Pool intervals and time first. The result is 98.933802 → 111.333217 delivered intervals per wall second (+12.533042%), or 100.598842 → 113.049647 per loop second. The mean cost per round rose from 27.427319 to 27.614489 ms. Progress per round rose from 2.759156 to 3.121808. Acceptance increased from 36.3685% to 40.2522%. Dropping 628 rounds per panel accounted for the gain. The raw TRIAL wall_tps field counts the prefill decision, so use POOL for cross-workload rates.

| Family | Fill | Adapt |
|---|---:|---:|
| AIME | 127.522795 | 135.037559 |
| Code | 124.766170 | 138.084256 |
| Story | 58.566693 | 65.170787 |
| Structured | 145.694852 | 165.799048 |
| Translation | 92.189044 | 112.716441 |

All five groups improved. A second seed varies sampling on known prompts. It does not establish transfer to independent data or the full-length corpus. The second-seed 16,384-token continuation is a separate contrast.

## V09 · 22:46:02–23:05:35 UTC · Confirm the gain on 16,384-token continuations

The Spark job `gb33-long` ran `bash release33/"$d"/04-heldout.sh long` with the V07 executables. It exited zero. Copy the [678,145-byte raw record](../scripts/04-long.txt.gz) from the experiment parent as `04-long.txt` and compress via `gzip -n 04-long.txt`. From the scripts directory run `python3 04-compare.py 04-short.txt.gz 04-long.txt.gz >04-summary.txt`. The [combined reduction](../scripts/04-summary.txt) includes each compressed SHA-256, prompt-level result, pair and pooled denominator. All four warmups and all four runs of both questions agree on input IDs, seed, token cap, output IDs and terminal state. Each trial delivers 32,768 output tokens and 32,766 measured intervals. Neither output terminated early.

| Arm | Wall s | Verification s | Rounds | Accepted / drafted |
|---|---:|---:|---:|---:|
| A1 | 303.187437 | 302.913268 | 10,327 | 22,443 / 62,408 |
| B1 | 271.392128 | 271.117259 | 9,254 | 23,514 / 63,373 |
| B2 | 268.829683 | 268.554737 | 9,254 | 23,514 / 63,373 |
| A2 | 286.342661 | 286.068450 | 10,327 | 22,443 / 62,408 |

The two paired wall gains are 11.715634% and 6.514525%. Pooling the intervals against time gives 111.159719 → 121.305728 (+9.127415%). AIME 15 improves 106.823097 → 114.599051 (+7.2793%) and AIME 30 improves 115.863341 → 128.846189 (+11.2053%). Inside the verification loop alone the rate is 111.263216 → 121.429314, with 3.172848 → 3.540739 delivered intervals per round. Rounds cost 28.516593 → 29.158850 ms (+2.2522%) and the number of rounds fell 10.3902%. The shorter match check against ordinary sampling in V05 remains the independent reference. Here both sides use the same speculative target path.

Keep the larger initialized prior and emitted-token updates. The implementation is preserved as `0d07a18` and `e53bba8` after the rebase. Rebuild [the article figure](../scripts/gb10-033-vocabulary.png) using `MPLCONFIGDIR=/tmp/gb10-mpl python3 05-figure.py` with the V05 and V08 summaries. The renderer produced a 1,920 × 864 PNG. Reviewed the two axes and all ten labels against the source tables.
