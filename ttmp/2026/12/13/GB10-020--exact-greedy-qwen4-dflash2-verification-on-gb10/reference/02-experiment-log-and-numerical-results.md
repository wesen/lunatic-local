---
Title: Experiment log and numerical results
Ticket: GB10-020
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
LastUpdated: 2026-12-13T22:38:16.315149519-05:00
WhatFor: ""
WhenToUse: ""
---

# Matching native Qwen4 single-slot DFlash2 with the original greedy target

All times UTC on 2026-12-14. Use the parent path in GB10-002. The model and draft are the native safetensors from GB10-011. Start a separate tmux session per run and serialize GPU use. The original six answers are the plain FP8 decode rows from the first run.

## V01 · 03:39:00–03:47:43 · Arithmetic controls

[00-build.sh](../scripts/00-build.sh) with argument `multi` temporarily applies [00-extend.py](../scripts/00-extend.py) to `perf_qwen4_cuda`. The [build log](../scripts/00-build.txt) pins the result. [01-compare.sh](../scripts/01-compare.sh) with `baseline m1 qsa m1qsa nosplit head dense bf16` compares 3 stock prompts (cap 64) and 3 benchmark prompts (cap 128). Every run prompts the two engines with identical IDs. Tap raw output IDs before rendering. Context 32,768 and chunk 2,048. Mode errors from the final parity assertion are retained in [the transcript](../scripts/01-matrix.txt). Run `python3 03-analysis.py 01-matrix.txt 02-rows.txt` after V02. [The reducer](../scripts/03-analysis.py) also computes equal prefix lengths and generation throughput excluding the first token from the count.

| Change | Speculative = own plain | Own plain = original |
|---|---:|---:|
| Stock | 2/6 | 6/6 |
| Disable one-row HC down | 6/6 | 2/6 |
| Disable QSA tensor cores | 1/6 | 1/6 |
| Disable both | 6/6 | 2/6 |
| Disable split K | 6/6 | 1/6 |
| BF16 output head | 3/6 | 4/6 |
| BF16 dense input | 6/6 | 1/6 |
| BF16 option | 6/6 | 1/6 |

Stock agrees on math and the short code answer. Other equal prefix lengths were 13, 22, 55 and 4. Turning off the single-row kernel makes the two paths agree by changing the reference answers. That is a useful diagnostic and an unsuitable acceptance test.

## V02 · 03:47:08–03:49:18 · Repeat the two-plane reduction for each row

Use [02-build.sh](../scripts/02-build.sh) with `qnative first` on a separate dev tree at the pre-change source. [02-rows.py](../scripts/02-rows.py) adjusts the existing kernel addresses and launch grid. [Build](../scripts/02-build.txt) and [comparison](../scripts/02-rows.txt) used `01-compare.sh baseline m1` in that tree. [Summary](../scripts/03-summary.txt) shows 6/6 matching own plain **and** 6/6 matching original plain for the row-wise kernel. Each token takes a distinct grid z coordinate. Write split s of token i and output j at `(s*M+i)*N+j`. The reduction still uses the original two partials.

## V03 · 03:52:46–03:55:19 · HTTP single and parallel controls

Use GB10-011 `08-serve.sh qnative/target/debug q4 MODE 32768 1 single features long` for [plain](../scripts/05-plain.txt) and [df2](../scripts/05-df2.txt), then `df2 8192 2 parallel` for [parallel](../scripts/05-parallel.txt) and `df2 32768 1 long` for [the retry](../scripts/05-long2.txt). GB10-011 `09-reduce.py 05-plain.txt 05-df2.txt 05-parallel.txt` produced [05-summary](../scripts/05-summary.txt). Digests agree for 11 short replies and 5 feature tests. Nine fixed-length generations had median 58.183882 and 130.818533 tokens/s. The first draft server reported a 2,048-token cap via `/v1/models` despite the 32,768 request. Its two document requests returned empty text after 15.199 and 14.520 ms. The retry reported 32,768 and returned both correct answers. See GB10-023. Neither parallel completion matched its serial digest. The single-slot change deliberately leaves batched arithmetic unchanged.

## V04 · 03:54:22–04:10:26 · Clean release and real first layer

After combining the two dispatch branches, [04-release.sh](../scripts/04-release.sh) with argument `inknext` built the [six hashed release binaries](../scripts/04-release.txt). The build includes GB10-018. Separately at 03:59:30, [06-anchor.sh](../scripts/06-anchor.sh) with argument `qnative` inserted [06-anchor.rs](../scripts/06-anchor.rs) in a disposable tree, stopped after layer zero's attention hyperconnection and compared the same first row. Read [06-anchor.txt](../scripts/06-anchor.txt) at `ANCHOR`.

With equal normalized input words, the stock eight-way reduction changed 248 of the 260 FP32 sums. The first dimension was −18.848196 versus −18.848198. Four 16-bit words in the injection buffer changed. The low-rank BF16 values and first mixed embedding still matched. Verification with 4, 8, 12 and 16 rows changed zero sums and zero output words. A forced 32-row trial also fixed down projection but changed 1,670/2,048 later BF16 output words. `SuffixHashTable::try_extend` appends at most eight tokens to an eight-token base. Its actual maximum is 16. The 32-row dispatch branch is unreachable in the current single-slot algorithm.

## V05 · 04:17:07–04:17:15 · Kernel regression

Run [07-kernels.sh](../scripts/07-kernels.sh) with argument `qnative` on the production code. [Ten tests passed](../scripts/07-kernels.txt), including a comparison of each split partial for all tested widths with independent one-row calls. The scratch allocation must hold at least `16 × 8` row planes for non-verification and `MAX_VERIFY_W × 2` for verification, even with a configured chunk of 64. The code uses the maximum of the required counts.

## V06 · 04:27:07–04:34:24 · Long suffix matches

Generate the public inputs using [GB10-022 input extraction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/01-inputs.py). Copy the generated `inputs.json` to the same ticket path in the test tree. In `qnative` use the tracked runner and the stock `perf_qwen4_cuda.rs` at `c815ce8`. Run [08-wide.sh](../scripts/08-wide.sh) with `qnative eager baseline w8`. [08-wide.py](../scripts/08-wide.py) inserts the public structured JSONL request, records width counts and prevents reading unwritten host memory if no graph executes. The temporary CLI changes are restored after compilation. [Full input and output IDs](../scripts/08-wide.txt) feed `python3 03-analysis.py 08-wide.txt` to produce [the comparison](../scripts/08-summary.txt). Context 16,384, chunk 4,096, cap 8,192.

| Policy | Rounds at widths 4,8,12,16,32 | Accepted / offered | Seconds | Generated/s | Plain/s | Matched IDs |
|---|---|---|---:|---:|---:|---:|
| Default | 0,106,0,795,0 | 7297/12667 | 45.621219892 | 179.544 | 57.446 | 8192/8192 |
| `Q4_NO_W16=1` | 0,1286,0,0,0 | 6912/9002 | 49.251934325 | 166.308 | 56.837 | 8192/8192 |

Count 8,191 timed intervals. Raw CLI throughput counts the first token and prints 179.6 and 166.3. The offered counts include each final verification block even when the sink hits the cap. The difference is 7.96% relative to eight rows. Both outputs agree with both plain runs. The greedy, dev-profile, instrumented direct measurement ran alongside a CPU release build. The public ninfer number instead uses its stochastic profile, a different quantization and full one-second steady intervals.

## V07 · 04:35:19–04:35:46 · No-graph verification

V06 first ran a 128-token control with `Q4_NO_GRAPH=1`. The diagnostic stopped at `PROBE: no verify graph or eager work submitted`. `ensure_graph_df2_round` returned early, the launch branch was absent, and the normal loop would have consumed a host result without submitting the round. The plain path already executes an eager fallback. Extract the round from capture into `launch_df2_round` and invoke that exact routine if no graph exists. The command `08-wide.sh qnative eager` in [the fixed run](../scripts/09-eager.txt) matched 128/128 with ordinary decode in 21 rounds (12 at width 8 and 9 at width 16). The graph and direct paths now share verification, select, GDN/PLE commit and proposal.
