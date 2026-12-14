---
Title: Experiment log and numerical results
Ticket: GB10-027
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
LastUpdated: 2026-12-14T00:07:37.736123994-05:00
WhatFor: ""
WhenToUse: ""
---

# Locating the origin of a delayed speculative mismatch

## QSA01 · 2026-12-14 05:08:11 UTC · Compare the hidden state before every output head

Use the GB10-024 `budget` tree at `71ef538`, before adding the presence penalty, and the same native weights on the Spark. [00-dump.sh](../scripts/00-dump.sh) with argument `budget` installs [00-dump.rs](../scripts/00-dump.rs) temporarily and builds `probe-states`. Save [the source and build hashes](../scripts/00-build.txt). Run [00-run.sh](../scripts/00-run.sh) with `budget` from the GB10-002 root. It repeats the 150-token JSONL prompt through output 5,684 with seed 7632647173703958409, temperature 0.6, top-k 20, top-p 0.95, min-p 0 and no history penalty. On each iteration, read the 2,048 BF16 components in `scratch.mixed_bf16` going into the LM head for the committed rows only. The ordinary path walks the same history and counts unequal components. The prefill token is already committed before the comparison starts.

[Raw rows](../scripts/00-rows.txt) contain an initial warm-up whose history was overwritten before the plain run. `python3 00-read.py 00-rows.txt` resets at the start of the JSONL sequence. The temporary recorder distinguishes plain and speculative calls by width. Use it only with this recorded schedule, which contains no speculative widths of one. The main equivalence harness labels the modes directly. [Reduction](../scripts/00-summary.txt) shows 1,885 matching hidden rows out of 5,683. Every subsequent row differs. The first mismatch is row 1,886 at position 2,035, the first candidate in a width-16 block. It has 2,036 unequal components. The final disagreement in emitted IDs occurs 3,797 committed rows later. The same two draws were reconstructed independently in GB10-026.

## QSA02 · 05:11:49 UTC · Stop a verification block at the exact boundary

Positions 2,035 through 2,050 include the dense-attention limit at 2,048. The current runner chooses one branch from the end position of the entire speculative block. Test one change to its grouping. [01-split.sh](../scripts/01-split.sh) with `budget` temporarily shortens a crossing block to the number of dense rows still available and uses an ordinary launch when its width is irregular. [Build log](../scripts/01-build.txt) and [01-run.sh](../scripts/01-run.sh) repeat 8,192 outputs with all other options unchanged. [Captured rows](../scripts/01-rows.txt) and `python3 00-read.py 01-rows.txt` produce [the second reduction](../scripts/01-summary.txt). All 8,191 hidden rows agree. Their width distribution is 503 rows at width eight, 13 at width thirteen and 7,675 at width sixteen. Both outputs contain the same 8,192 IDs including prefill. Observed 194.048808 versus 55.414 tokens/s with instrumentation. Use this run for state comparisons only.

## QSA03 · 05:15:21–05:15:50 UTC · Identify the first operation

`python3 02-ids.py` extracts [the token sequence](../scripts/02-ids.txt) from the saved plain pass in GB10-024. An earlier attempt to feed `00-rows.txt` to the GB10-020 reader produced `UnboundLocalError` because this instrumented transcript has no MODE line. The corrected script uses the original `03-long.txt` for that line and the aligned history. Preserve the first 2,035 positions and 16 input IDs for the next step. Run [02-layer.sh](../scripts/02-layer.sh) with `budget`. It installs [02-layer.rs](../scripts/02-layer.rs) in the disposable test tree. Each case resets and prefills the same input before copying only the first row at several points within each layer. The temporary host-side tags in `start_pos` are separate from the device position passed to the kernels.

[Layer inspection](../scripts/02-layer.txt) shows the ordinary reference, a width-16 control with the original long path, the same path forcing four partial sums, and the dense calculation for every width 1 through 16. The original long path first differs at layer index 3, after the attention reduction. It changes 49 of 4,096 BF16 entries there, 171 of 2,048 at the following MLP input and 2,032 at the final head. Forcing four partials in the long path instead of eight restores every checked first-row component. Every dense width also agrees. Only the first row is compared in this isolation test. The 2,032 and 2,036 counts refer to distinct prefill and comparison procedures. End-to-end equality is checked separately in QSA02 and QSA04.

## QSA04 · 05:16:04–05:24:17 UTC · Permanent boundary and public sampling controls

`b575051` introduces `verify_span` in `crates/cuda/src/qwen4_runner.rs`. Given the start, proposed width and actual model budget, emit the lesser of the width and distance to the boundary while below it. At or above the boundary retain the requested width. Cache only the four regular graph shapes already selected by the controller. [03-build.sh](../scripts/03-build.sh) with `penalty post` runs the unit test over all remainders for widths 4, 8, 12 and 16. It generates the test client from the GB10-024 original with the new sampling field. [Build result](../scripts/03-build.txt) records binary `59eea35c…` and a successful test. Use [03-compare.sh](../scripts/03-compare.sh) with these arguments, without changing the case order.

| Arguments after the script name | Exact complete sequences | Direct structured decode tokens/s, speculative and ordinary | Rounds | Accepted / proposed |
|---|---:|---:|---:|---:|
| [post --iters 512 --penalty](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-mixed.txt) | 8/8 | 179.169 / 56.677 | 67 | 444 / 837 |
| [post --iters 8192 --solo](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-long.txt) | 2/2 | 187.590727 / 54.972833 | 905 | 7,293 / 12,668 |
| [post --iters 8192 --solo --penalty](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-public.txt) | 2/2 | 180.307802 / 54.935702 | 940 | 7,258 / 12,928 |

Use the GB10-020 reducer `03-analysis.py 03-mixed.txt 03-long.txt 03-public.txt` for [03-summary.txt](../scripts/03-summary.txt). The prefix column compares plain with speculative **within** the file. The `orig_plain` column compares to the first file, whose caps or settings differ. Each solo run includes a 32-token prime. The regular mixed run covers greedy, sampling with both signs of penalty, early stop, repeated prompts and wraparound seeds. A CPU release build overlapped this GPU test. Only the independent release server is used for a public speed comparison.

## QSA05 · 05:14:53–05:31:01 UTC · Independent release build

Prepare the `sampled` archive with GB10-002 `01-tree.sh` and overlay the tracked source at `d439739`. [04-release.sh](../scripts/04-release.sh) lists the precise source inventory and locked build command. The [release log](../scripts/04-release.txt) records all six binary hashes, CLI SHA-256 `e29e9984c77533e2f5868d7a6780a8af76a47e6b4af1235b90c022a959d57a1f` and 16m8.012s wall time. This build predates the candidate-ID staging optimization in `c0c10d9`. The corresponding API trial is in GB10-022 N05.
