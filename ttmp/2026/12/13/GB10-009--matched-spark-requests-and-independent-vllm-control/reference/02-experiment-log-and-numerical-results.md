---
Title: Experiment log and numerical results
Ticket: GB10-009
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
LastUpdated: 2026-12-13T20:58:44.153292477-05:00
WhatFor: ""
WhenToUse: ""
---

# One GB10 with two independent runtimes

Timestamps are UTC on 14 December 2026. Use the GB10-002 isolated working directory with the original release `df-final` and its development counterpart `df`, both containing the GB10-005 code at 1d37473. All GPU jobs run sequentially in tmux. Code changes in this ticket are diagnostic and restored on exit.

## R01 · 01:59:11–15 and 02:05:21–34 · Establish source and weight identity

Run [00-clones.sh](../scripts/00-clones.sh) on the workstation. [Three pinned revisions](../scripts/00-clones.txt) are siblings of this repository under `/home/manuel/code/others/llms`. The existing vLLM checkout was left untouched. The experiment uses the publisher's arm64 image, not that checkout.

- [sxuff](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2) provides the three short prompts, six Python overlays and live recipe.
- [tonyd2wild](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/tree/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a) supplies the 40-question test and the external table. No TensorFold runtime was run here.
- [z-lab](https://github.com/z-lab/dflash/tree/1a3834c3bcadca24a3b996ef102ec8dd957514a0) is a reference implementation, separate from the executables measured here.

Use [01-inputs.sh](../scripts/01-inputs.sh) on the Spark. [The record](../scripts/01-inputs.txt) includes package versions, the image index `c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e` and arm64 manifest `ecdf0ccc663d86332459f5a50a38c30861a5079bc3924aa08fdc657ef10dd648`. The image contained vLLM `0.1.dev25855+g7cb5dae22.cu130`, PyTorch 2.14.0 and Triton 3.8.0. Compared target files against the file manifest for `ed40e7da625f594fc9c4990f5f66be24873c22d7`. All listed checks passed, including the target shard (19,526,019,168 bytes, SHA-256 `65e60f51aa1284d4fb022584908c315270334d991828bb774af60584523539d1`), tokenizer and chat template. The Inco model SHA-256 is `217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee`, the same file as in GB10-005.

Run [02-overlays.sh](../scripts/02-overlays.sh) locally with the absolute Spark staging checkout path as its one argument. It extracts `scripts/serve.sh` as data plus exactly six pinned files using Git archive and transfers them to this ticket's Spark scripts directory. [02-overlays.txt](../scripts/02-overlays.txt) records source paths, destination paths and digests. The local clone remains the retrievable source of the overlays. The harness checks them again before launch.

## R02 · 02:05:34–02:14:31 · Reproduce vLLM locally

From the isolated parent use `bash repo/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/03-vllm.sh matched`. The container is offline with private IPC, loopback HTTP, read-only inputs, no extra capabilities and automatic removal. Use the existing image with BF16, Humming MoE, 262,144 context capacity, eight possible sequences, 4,096 batched tokens, one active request, INT4 group-128 draft head, INT8 draft body and seven guesses. Captured [service startup and counters](../scripts/03-server.log.gz) and [request output](../scripts/03-vllm.txt). The client runs inside the container. Its timing path uses `http.client` for the short test. The long client is the GB10-006 implementation with the served model ID substituted. The warmup and extra untimed token-ID calls are excluded.

| Three 160-token repeats per question | Prompt IDs | Median tokens/s | Draft rounds per request | Draft guesses | Accepted | Nonempty deltas |
|---|---:|---:|---:|---:|---:|---:|
| Code | 53 | 81.457352 | 37 | 259 | 126 | 37 |
| Prose | 54 | 58.677587 | 50 | 350 | 109 | 49 |
| Math | 44 | 81.858062 | 39 | 273 | 122 | 39 |

Pooled 81.45735211367389 tokens/s, median first event 169.594111 ms. The counter deltas across requests were 378 rounds, 2,646 guesses and 1,071 acceptances. The first code case counts more progress than its limit allows, so do not infer visible length by adding these counters. All nine hashes **individually** match the published stock and DFlash2 row hashes. The old `bench.json` has a stale count of six matches. Both independent clean-copy runs say nine. [The direct recomputation](../scripts/06-boundary.txt) includes file digests, the original median 83.34324471476256 and clean medians 83.56096566655367 and 83.6141812734855.

The long run used 23,684 tokens, 63,095 reasoning characters, 29 stops and 11 length limits. Its category medians were 95.2, 82.3, 92.7, 83.2, 70.4, 66.5, 71.7 and 113.4 tokens/s. Mean 84.425. First-event latency on the summary group was unusually high at a median of 2,495.274584 ms. This observation concerns this particular server launch. No general latency claim follows. The initial comparison script tried to read a native-only cached-token field that vLLM omitted. [06-first.txt](../scripts/06-first.txt) is partial stdout up to that KeyError. The revised checker uses the common measured fields and leaves missing telemetry unknown.

## R03 · 02:14:31–02:18:04 · Separate the two channel markers from the question

Run `bash repo/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/04-boundary.sh df`. The [temporary modifications](../scripts/04-boundary.py) choose between the exact unmodified low-effort prompt and one with the two trailing opener IDs removed. The 3 policies × 3 questions × 2 prompts × 3 repeats yield [54 records](../scripts/04-boundary.txt). The two prompt formats alternate order across repeats. The simple one-token, adaptive and fixed-width-eight policies agree on all 160 IDs at each input. Rates are direct engine callback rates and exclude HTTP, with median values over three repeats. The table starts the clock at the first token returned by the decoder, including any opener. The log also supplies the measurement starting after two generated markers.

| Mode and input | Code t/s | Prose t/s | Math t/s | Code rounds | Prose rounds | Math rounds |
|---|---:|---:|---:|---:|---:|---:|
| Plain checkpoint | 46.8014 | 47.9526 | 48.1612 | — | — | — |
| Plain preopened | 48.2968 | 48.0963 | 48.2447 | — | — | — |
| Adaptive checkpoint | 67.5521 | 85.5376 | 100.0445 | 56 | 42 | 37 |
| Adaptive preopened | 73.8688 | 71.7024 | 102.5110 | 51 | 53 | 37 |
| Fixed eight checkpoint | 55.9825 | 76.0645 | 88.6132 | 54 | 41 | 37 |
| Fixed eight preopened | 58.9165 | 61.7174 | 100.5328 | 52 | 50 | 34 |

Use the raw [IDs returned separately by vLLM](../scripts/03-ids.txt). All three checkpoint prompts match vLLM token for token. The preopened native prompts append exactly 200001 and 200008, which both runtimes generated themselves for the checkpoint format. After removing those generated markers from the local checkpoint stream, the two local formats first differ after 103, 49 and 2 additional IDs. Prefilling the markers and generating them by one-token decode give different numerical histories even when the visible IDs agree. Across vLLM and native on identical checkpoint prompts, common generated prefix lengths are 50, 43 and 4 IDs respectively. These observations locate divergence. They do not identify a particular arithmetic operation as its cause.

## R04 · 02:22:43–02:27:55 · Match the streaming boundary in a disposable build

Run `bash repo/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/05-matched.sh df df2`. The [patch generator](../scripts/05-matched.py) removes the prefilled assistant segment, leaves the model end-of-sampling stop, handles the thinking and text markers in the streaming OpenAI response and suppresses the message delimiters from visible text. The nonstreaming canary still prints the raw model framing. The patch expects only the single-turn test shape. It leaves the original renderer on disk after exit. Rust uses development optimization level 1. The original release uses stronger host optimization. Both use the same optimized device kernels. A separate CPU release compilation overlapped this run, so the comparison is diagnostic.

[Matched log](../scripts/05-matched.txt) contains two consecutive server launches. From the ticket `scripts` folder run `python3 06-reconcile.py 04-boundary.txt 05-matched.txt`. This reconstructs [06-matched.txt](../scripts/06-matched.txt) using the pinned sibling repository and the GB10-004 and GB10-006 original clients' checks. The script splits logs by server launch before associating spec counters. Short-stream rates were 69.11892272551171, 89.11733087231396 and 104.01327162245553 tokens/s, giving pooled 89.11733087231396, median first event 207.021582 ms. Zero of nine response hashes match published vLLM. Per-request rounds by question were 56, 42 and 37.

| Protocol, tokens/s | Coding | Math | JSON | HTML | Prose | Narrative | Summary | Counting | Mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Local vLLM | 95.2 | 82.3 | 92.7 | 83.2 | 70.4 | 66.5 | 71.7 | 113.4 | 84.425 |
| Native with checkpoint framing | 101.1 | 104.9 | 109.1 | 95.7 | 85.5 | 85.4 | 88.2 | 153.1 | 102.875 |

The long arm emitted 24,184 tokens with 64,072 reasoning characters, 31 stops and 9 length finishes. The 5,386 rounds checked 28,894 guesses with 18,828 accepted, 252,667.0 ms in verification and 4.482733 visible positions per round after the first. No prompt cache hits. Median first event 206.2289345 ms. One of 40 output digests matched vLLM, although all prompt lengths agreed. Unlike the three low-effort prompts, only lengths were compared at this point for the 40 prompts. These measurements compare service configurations with different outputs. Rerun explicitly against the native plain decoder before interpreting exactness.

## R05 · 02:31:55–02:41:34 UTC · Matched single-token control

Run `bash repo/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/05-matched.sh df plain` in the same working directory. [Plain log](../scripts/05-plain.txt) and [independent comparison](../scripts/06-plain.txt) result from appending `05-plain.txt` to the R04 verification command. The nine short streams had median 48.47293362158998 tokens/s and first event at 176.248 ms. The eight-category mean on the 40 longer questions was 47.425. The plain arm generated 24,184 tokens and 64,072 reasoning characters with 31 stops and 9 length finishes. The ordered digests, finish reasons and usage all match R04 on **49/49** measured requests. The warmups and canary are excluded. No reference answer changed between the native arms.

## R06 · 02:41:34–02:42:25 UTC · Force both output sequences through the same local proposer

Run `bash repo/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/07-force.sh df`, with GB10-007 `03-trace.py` and `03-prompts.txt` present in its sibling ticket. The [generator](../scripts/07-force.py) reuses the earlier code, changing the source of the next input ID. At each position, evaluate the local single-token target and record the local proposal. For one path feed the locally predicted ID. For the other path feed the corresponding stored vLLM ID. The hidden states in both cases are from the local target. This distinction matters. The second experiment measures a counterfactual proposal on the other sequence. It is neither local greedy decoding nor a direct capture of vLLM internal activations.

The [954-anchor record](../scripts/07-force.txt) holds 3 questions × 2 paths × 159 starts with 7 proposed tokens per start. `python3 08-progress.py` reproduces [08-progress.txt](../scripts/08-progress.txt). Walk each sequence by selecting the first failed proposal or one token beyond a fully accepted block. Truncate progress at 160. Include the last one-token pass in the total. The first analysis found 55 passes compared with 54 logged for local code. At position 158 the engine handles one remaining token via `step_m1_taps`, charging time but never incrementing the speculative-round counter. That exact accounting also affected math. The script now checks the full local pass count against logged speculative rounds plus those single-token steps.

| Input | Target agrees on forced history | Seven hits on local history | Seven hits on forced history | Local passes | Forced passes | vLLM reported speculative rounds |
|---|---:|---:|---:|---:|---:|---:|
| Code | 152/160 | 22 | 63 | 55 | 34 | 37 |
| Prose | 132/160 | 33 | 30 | 41 | 52 | 50 |
| Math | 149/160 | 46 | 28 | 38 | 39 | 39 |
| Total | 433/480 | 101 | 121 | 134 | 125 | 126 |

Every local greedy history matches its earlier R03 plain IDs. The 21-pass coding reduction exceeds the **net** nine-pass difference because prose requires 11 additional passes and math one. The vLLM counter grows in complete draft blocks and can include proposal work past the output cap. A one-pass aggregate difference is too small to attribute across these counting rules. A direct, reproducible conclusion is that the same proposer running on the two code answers needs materially different numbers of target passes even when the user prompt and inference code remain fixed.

## R07 · 02:50:33–02:55:35 UTC · Repeat the checkpoint-template experiment with the compact head

Use the GB10-008 source tree containing 08d119c. The timed renderer remains a disposable diagnostic change and uses the same development profile as R04. Run `bash repo/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/05-matched.sh compact df2`, capture [the complete log](../scripts/05-compact.txt) and execute the following from the ticket's `scripts` directory. See [all reductions](../scripts/06-all.txt).

```bash
python3 06-reconcile.py 04-boundary.txt 05-matched.txt 05-plain.txt 05-compact.txt
```

The short stream median was 94.59168247958995 tokens/s, median first event 199.039114 ms. Coding, prose and math were respectively 69.5187167037975, 94.59168247958995 and 107.57397790913967 tokens/s. The counts per request were 58, 42 and 37 speculative rounds. Relative to the local vLLM control we gained 16.12% on this pooled number. The coding request itself was slower than vLLM (69.52 vs 81.46). All nine digests matched local plain and all nine differed from vLLM.

The category medians were 108.2, 108.3, 110.9, 96.4, 88.1, 88.3, 91.7 and 160.2 tokens/s in the order used in R04. The mean was 106.5125. This exceeds the local 84.425 by 26.16% under these configurations. The independent runtime produced 500 fewer completion tokens. Relative to the full native head we used 59 more rounds (5,445 vs 5,386), 584 fewer guesses (28,310 vs 28,894), 57 fewer accepts (18,771 vs 18,828) and 7,021.7 fewer verification milliseconds (245,645.3 vs 252,667.0). Median first event 204.7853575 ms. The same 24,184 completion tokens, reasoning length, stop counts and ordered digests as R04–R05 matched all 40 local responses. These are two diagnostic streaming comparisons and one native release result in GB10-008. Do not merge them or change the default template to improve a score.

## R08 · 03:12:50–03:16:29 UTC · Audit all forty sets of prompt IDs independently

The earlier R04 check showed that reported lengths agreed. To rule out token substitutions at the same length, run `bash repo/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/09-tokens.sh df tokens9` after R02. The [generator and client](../scripts/09-ids.py) reuse the GB10-006 parser rather than executing the upstream data script. A minimal probe produced 80 NUL-delimited fields (forty pairs of label and string). The disposable Rust harness uses the normal HF tokenizer and truncates the rendered request exactly before the first model message, identical to R04 on these single-turn prompts. It restores the original source. For the independent check the wrapper reuses the R02 image, model, exact overlays and server flags. Only the measurement client changes. In nonstream mode it asks for one token and requests raw IDs. The other compilation in progress at this point was unrelated to ID equality. No numbers from this run enter timing aggregates.

[Complete ID lists](../scripts/09-tokens.txt), [isolated server log](../scripts/09-server.log.gz) and [hash comparison](../scripts/10-check-ids.txt) give 40/40 token sequences equal, 3,870 input tokens total. Running `python3 10-check-ids.py` checks all 160 earlier length records and compares every ID rather than the hashes alone. This is a fresh reconstruction, not a capture of the timed SSE call. Python's multiprocessing tracker printed a semaphore cleanup warning on server shutdown. The clients had completed all 40 records and the disposable container exited.

The matched-frame digest and token differences are therefore generation differences at the same reproduced input. They do not establish that either model is more accurate. For future comparisons retain the rendered prompt IDs, output digest, counts by channel, finish reason, draft counters and clock together.
