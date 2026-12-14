---
Title: Experiment log and numerical results
Ticket: GB10-034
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
LastUpdated: 2026-12-14T11:45:25.071903882-05:00
WhatFor: ""
WhenToUse: ""
---

## P01. Locate the disagreement and register the experiment

Source `5fc77bc` with GB10-033 fixtures from `e2b47e2`. The first public run uses temperature 0.6, top-k 20, top-p 0.95, min-p 0 and presence penalty 1. `q4_df2_selector_walk` in `crates/cuda/cu/qwen4_dflash2.cu` chooses the greatest of sixteen corrected scores at every step. `Qwen4Cuda::generate_stream` in `crates/cuda/src/qwen4_runner.rs` draws the target at absolute output positions. `q4_df2_accept_advance` emits matched proposals and one correction or bonus. In contrast, local ninfer `src/models/qwen4/program/dflash.cpp` invokes `accept_sparse` from `src/ops/sampling/decision.cu`. Its probability-ratio decision makes a different seeded transcript possible even when both engines sample the same law. The experiment keeps the engine's existing transcript contract and acceptance rule.

Pre-register one greedy and eight modified policies. Penalty takes 0, 0.5 or 1. Temperature takes 0, 0.3 or 0.6. Each grid uses the actual draft endpoint, the actual target endpoint and one midpoint to expose overshoot without fitting a separate parameter per task. Sorted candidate sampling retains a cumulative 0.95 of the probability mass over the available sixteen scores. Each draw uses the high 24 bits of SplitMix64 with the same seed and generated index as the target. A temperature of zero picks the maximal corrected score. Presence considers prior generated IDs including the anchor and excludes the prompt. The draft never has access to target logits.

Select the largest lower bound on additional matching positions in the `fit` trace, preferring the unchanged rule on ties with zero. Evaluate that selection on `test` and `beyond` without refitting. For an observed round with \(a\) matching tokens, the first change at zero-based index \(i<a\) costs \(a-i\) matches. A change that repairs the first rejection earns at least one. Any subsequent corrected scores would depend on the new predecessor. Do not extrapolate the remaining positions. This bounds same-start matching proposals within the observed output window. It does not bound elapsed time or recursively resegmented streams. A true speed improvement needs a live comparison.

## P02. Build and check the recorder

At 16:47 UTC the tmux job `gb34-capture` was queued after `gb33-matrix` on the isolated Spark. Recreate a `coupling34` tree from GB10-002, overlay the engine at `5fc77bc`, copy the GB10-022 input SHA from `01-inputs.py`, GB10-024 `00-build.sh`, GB10-033 `00-probe.rs` and `01-fixtures.py`, and this ticket's scripts. From the tree's parent run `bash coupling34/$D/scripts/00-record.sh coupling34`. The script restores the modified CUDA translation unit and both Rust files. It saves each raw response as token IDs and writes one compressed binary per group under this ticket's scripts folder. Download these and run `python3 01-choices.py 00-record.txt`. Diagnostic builds exclude extensions with `Q4_NO_W16=1` and choose eight even after a rejection. The existing `verify_span` can still shorten the verification at the QSA boundary.

Every record is a little-endian vector of 256 four-byte words. Words 0–5 store emitted count before the round, width, produced count including correction, starting context, nanoseconds and short-context flag. Words 8–15 are the anchor and proposals. Words 16–23 contain the target outputs padded to eight. Words 24–27 hold cap, prompt length and seed in low/high halves. Word 32 starts seven groups of 32 floats each. The first sixteen are scores after bilinear correction and softcap. The last sixteen are exact float representations of vocabulary IDs. The recorder uses the optional confidence pointer only in this disposable single-sequence build. It acquires the current values after synchronization and before the next graph replaces them.

The `fit` group uses each public task at the first seed, `test` at the second. The 1,024-token cap matches the short GB10-030 structured controls. `beyond` uses the third seed, all three AIME problems and one public prompt each from code, story and structured output. Its 4,096 cap is the original scenario length and permits verification on both sides of the boundary. The measured translation answers fit inside the shorter window. A translated answer is already included for each seed in the first two groups.

`bash "$D/scripts/00-local.sh"` succeeded with two Rust parses and NumPy 1.26.4 reading a little-endian word as 1, see `00-local.txt`. `python3 "$D/scripts/01-choices.py"` passed reference high bits, wrapping, an intentional gap in round IDs, tie selection and a CDF boundary. See `01-probe.txt`. These checks precede hardware observation.

## P03. Reconstruct 18,143 rounds and select before inspecting the held-out seeds

At 18:16:45–18:27:34 UTC the Spark capture finished with status zero. The [log](../scripts/00-record.txt) was copied with SHA-256 `405941dbf871feedf056b4ae399a83ac5b8f49ba5eacbbafe99a628878fc128f` before stripping a trailing space on each of the first two GROUP lines. Keep [fit](../scripts/fit.bin.gz), [test](../scripts/test.bin.gz) and [beyond](../scripts/beyond.bin.gz) beside it. The analyzer checks every uncompressed SHA against the acquisition log and reconstructs every target prefix from the block records. Run `python3 01-choices.py 00-record.txt >01-results.txt`. Before the full reduction I ran it on the prefix through ENDGROUP fit and then compared that prefix to the corresponding raw bytes with `cmp`. The unchanged rule won. See [all scores](../scripts/01-results.txt).

| Partition | Rounds | Comparable draft positions | Top 1 correct | Target in 16 | Target missing | Extra matches, lower estimate at penalty 1 and temperature 0.6 |
|---|---:|---:|---:|---:|---:|---:|
| fit | 5,309 | 14,626 | 9,926 | 11,587 | 3,039 | −527 |
| test | 5,231 | 14,355 | 9,697 | 11,386 | 2,969 | −503 |
| beyond | 7,603 | 20,741 | 13,855 | 16,666 | 4,075 | −1,067 |

These positions include matches up to the first rejection and that rejection, when one exists. Later positions with a different prefix are incomparable. The resulting 66.8–67.9% hit fraction must not be compared to all attempted rows in a service acceptance counter. Warmup rows were checked and then excluded. At penalty 1 and temperature 0.6, changing 1,726 test blocks broke 358 previously successful prefixes, lost 728 matching tokens and repaired 225 rejections. Subsequent gains are unknown. The half penalty alone scored −30, −63 and −59. None of the eight variants dominated on this conservative measure. The unchanged option scored zero throughout. A direct test of the full coupling policy can still identify any improvement hidden by the bound. GB10-041 reuses the scores for deciding how many positions to verify without altering proposals.

## P04 · 22:19–22:22 UTC · Use the target variate in a real proposal

Use the [trial generator](../scripts/02-candidate.py) and [shared selection function](../scripts/02-draw.cuh) on a disposable archive of `c5279e1aa0292e0234644699ab6021a340845a64`. The supported experimental domain is a sampled GB10-022 request, one slot, no tensor parallelism, K=16 selector, temperature 0.6, presence penalty 1, top-p 0.95, min-p 0 and top-k 20 on the target. The candidate set can only supply sixteen entries. Normalize on that set after the penalty. Preserve the target's descending score order and ascending ID tie break. Derive the uniform from the 24 high bits of SplitMix using `new_position - initial_position + 1 + draft_step` as the generated token index. The target row sampler applies one further increment. The target's implementation stays untouched.

The draft needs four graph-stable fields. Store the original seed, prompt end, address of the host-mapped first-occurrence rows and address of the device's consumed count. A staged ID counts if its first row is nonzero and no later than the last consumed input. Also include the new anchor and any already selected IDs from this block. Exclude the prompt. At the first proposal the consumed count is zero. This uses the previous commit's device result before CPU cleanup without changing state. A 64-bit pointer grows the temporary selector parameters from 160 to 168 bytes on both sides. Filling the draft with independent categorical draws would lose the shared random number being tested. The simpler existing top-one selector remains the control.

Probes ran with g++ 13.3.0 and NumPy using a one-value binary round trip through `subprocess.run`. A generated C++ process then ran the same selection function on every P03 comparable prefix with fresh packed IDs in tie order. Presence was split between committed positions, current prefix and unused rows. Run `python3 "$D/scripts/02-check.py"`. All 14,626 fit, 14,355 test and 20,741 beyond choices and all 49,722 variates agreed exactly with P03. See [the replay](../scripts/02-replay.txt) and [CPU fixture](../scripts/02-check.cpp). This validates the function against the offline calculation on a host and does not assert that the device uses identical exponentials.

The [local parse](../scripts/02-local.txt) covers both shell entry points and the three generated Rust modules. For reproduction from the Spark parent, copy this ticket and the GB10-041 builder and panel under the `walk34` archive. Keep the common sources and input in `repo` as in GB10-041 D05. The wrappers below select those same test drivers. The queued order is `gb34-build`, `gb34-cross`, `gb34-short` after `gb41-long`.

```bash
D=ttmp/2026/12/14/GB10-034--couple-qwen4-draft-proposals-to-the-target-sampler-on-gb10
d=walk34/$D/scripts
bash "$d/02-build.sh" walk34 "$D"
bash "$d/03-panel.sh" walk34 "$D" cross
bash "$d/03-panel.sh" walk34 "$D" short
```

Run the GB10-041 `03-compare.py` on the cross and short logs from the local repository root. Look first at token equality against the ordinary reference and both directions of the 15-request panel. Keep the shorter release test as a rejection criterion because P03 already favored top one. Investigate longer contexts if this intervention survives its first independent throughput check.
